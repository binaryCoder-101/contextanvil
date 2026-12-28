/** A piece of text that is in both versions, only in the old one, or only in the new one. */
export interface Change {
  kind: "same" | "removed" | "added";
  text: string;
}

/** Above this many comparisons the middle is shown as one replaced block, to stay fast. */
const MAX_COMPARISONS = 4_000_000;

/** What changed between two texts: word by word, or line by line for JSON. */
export function diff(before: string, after: string, unit: "words" | "lines" = "words"): Change[] {
  const split = unit === "words" ? /(\s+)/ : /(?<=\n)/;
  const a = before.split(split).filter((s) => s !== "");
  const b = after.split(split).filter((s) => s !== "");

  // In JSON, a line also gets or loses its comma when only the line after it changes.
  const key = (s: string | undefined) => (unit === "lines" ? s?.replace(/,?\n?$/, "") : s);

  // Shortened texts mostly share their start and end, so those are compared directly.
  let start = 0;
  while (start < a.length && start < b.length && key(a[start]) === key(b[start])) start++;
  let end = 0;
  while (
    end < a.length - start &&
    end < b.length - start &&
    key(a[a.length - 1 - end]) === key(b[b.length - 1 - end])
  ) {
    end++;
  }
  const changes = [
    ...a.slice(0, start).map((text): Change => ({ kind: "same", text })),
    ...middle(a.slice(start, a.length - end), b.slice(start, b.length - end), key),
    ...a.slice(a.length - end).map((text): Change => ({ kind: "same", text })),
  ];
  return joined(changes);
}

/** The part that differs, by the longest sequence of pieces both sides have in common. */
function middle(
  a: string[],
  b: string[],
  key: (s: string | undefined) => string | undefined,
): Change[] {
  const removed = (text: string): Change => ({ kind: "removed", text });
  const added = (text: string): Change => ({ kind: "added", text });
  if (a.length * b.length > MAX_COMPARISONS) return [...a.map(removed), ...b.map(added)];

  // common[i][j] = how many pieces a[i:] and b[j:] can share, filled in from the end.
  const width = b.length + 1;
  const common = new Uint32Array((a.length + 1) * width);
  const at = (i: number, j: number) => common[i * width + j] ?? 0;
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      common[i * width + j] =
        key(a[i]) === key(b[j]) ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
    }
  }
  const changes: Change[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    const left = a[i];
    const right = b[j];
    if (left !== undefined && key(left) === key(right)) {
      changes.push({ kind: "same", text: left });
      i++;
      j++;
    } else if (right === undefined || (left !== undefined && at(i + 1, j) >= at(i, j + 1))) {
      changes.push(removed(left ?? ""));
      i++;
    } else {
      changes.push(added(right));
      j++;
    }
  }
  return changes;
}

/** Neighbours of the same kind become one piece. */
function joined(changes: Change[]): Change[] {
  const result: Change[] = [];
  for (const { kind, text } of changes) {
    const last = result.at(-1);
    if (last?.kind === kind) last.text += text;
    else result.push({ kind, text });
  }
  return result;
}
