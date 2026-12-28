/**
 * Reads server-sent events: text lines like `data: {...}`, with an empty line after each event.
 * The browser's own `EventSource` can only send GET requests, and ours is a POST.
 */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = ""; // the network cuts the text anywhere, even inside a line
  let data: string[] = [];
  try {
    while (true) {
      const { value, done } = await reader.read();
      rest += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const lines = rest.split("\n");
      rest = lines.pop() ?? "";
      for (const raw of lines) {
        const line = raw.replace(/\r$/, "");
        if (line === "") {
          if (data.length) yield data.join("\n");
          data = [];
        } else if (line.startsWith("data:")) {
          data.push(line.slice(5).replace(/^ /, ""));
        } // other lines are comments (`: ping`) or fields we do not use
      }
      if (done) return; // an event without its empty line is incomplete, so it is dropped
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}
