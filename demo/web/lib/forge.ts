/**
 * What the moving parts of a page tell each other. It is not React state, because the canvases
 * listen to it as well, and none of this should make React draw anything.
 */
interface Strike {
  x: number;
  y: number;
  /** From 0 to 1. */
  power: number;
  /** How wide the thing is that came down. Then sparks fly only from both of its ends. */
  width?: number;
}

let quiet = false;
const quietWatchers = new Set<() => void>();
const strikeWatchers = new Set<(strike: Strike) => void>();

/** Whether the visitor has paused the page. Then nothing moves by itself, also not the background. */
export const isQuiet = () => quiet;
export function setQuiet(next: boolean) {
  if (quiet === next) return;
  quiet = next;
  document.documentElement.toggleAttribute("data-quiet", next);
  quietWatchers.forEach((watcher) => watcher());
}
export function onQuiet(watcher: () => void) {
  quietWatchers.add(watcher);
  return () => void quietWatchers.delete(watcher);
}

/** Something hit the anvil at this point of the window. Sparks fly, and the honeycomb gets hot. */
export function strike(at: Strike) {
  strikeWatchers.forEach((watcher) => watcher(at));
}
export function onStrike(watcher: (strike: Strike) => void) {
  strikeWatchers.add(watcher);
  return () => void strikeWatchers.delete(watcher);
}

type Color = readonly [number, number, number];
/** The colors of cooling metal, from cold to white-hot. */
const DARK: readonly Color[] = [
  [74, 20, 16],
  [196, 52, 24],
  [255, 122, 46],
  [255, 184, 104],
  [255, 244, 224],
];
/** On white paper, white-hot would be invisible: here the hottest is a full orange. */
const LIGHT: readonly Color[] = [
  [246, 205, 184],
  [244, 160, 118],
  [240, 118, 58],
  [235, 92, 28],
  [214, 66, 12],
];
const STEPS = 32;

/** The color for a heat from 0 to 1, as `rgb(...)`. Made once, because it is asked for a lot. */
function ramp(colors: readonly Color[]): string[] {
  return Array.from({ length: STEPS + 1 }, (_, i) => {
    const at = (i / STEPS) * (colors.length - 1);
    const low = colors[Math.floor(at)] ?? colors[0];
    const high = colors[Math.ceil(at)] ?? low;
    const mix = [0, 1, 2].map((c) => {
      const [a, b] = [low?.[c] ?? 0, high?.[c] ?? 0];
      return Math.round(a + (b - a) * (at % 1));
    });
    return `rgb(${mix.join(" ")})`;
  });
}
const RAMPS = { dark: ramp(DARK), light: ramp(LIGHT) };

export function heatColor(heat: number, dark: boolean): string {
  const step = Math.round(Math.min(Math.max(heat, 0), 1) * STEPS);
  return RAMPS[dark ? "dark" : "light"][step] ?? "transparent";
}

/** A color like #a1b2c3, mixed with white (`light` up to 1) or with black (down to -1). */
export function metal(hex: string, light: number): string {
  const goal = light > 0 ? 255 : 0;
  const parts = [1, 3, 5].map((at) => {
    const own = Number.parseInt(hex.slice(at, at + 2), 16) || 0;
    return Math.round(own + (goal - own) * Math.abs(light));
  });
  return `rgb(${parts.join(" ")})`;
}
export const isDark = () => document.documentElement.classList.contains("dark");

/** A spark that flies off the metal: it is thrown, falls, and cools down. */
interface Spark {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  cooling: number;
}
const GRAVITY = 900;
const MOST_SPARKS = 90;

export class Sparks {
  private all: Spark[] = [];

  /** Throws some sparks. `lean` pushes them to the left (-1) or to the right (1). */
  throw(x: number, y: number, count: number, speed: number, lean = 0) {
    for (let i = 0; i < count && this.all.length < MOST_SPARKS; i++) {
      const angle = -Math.PI / 2 + (Math.random() - 0.5) * 2.5 + lean * 0.7;
      const force = speed * (0.35 + Math.random() * 0.9);
      this.all.push({
        x,
        y,
        vx: Math.cos(angle) * force,
        vy: Math.sin(angle) * force,
        life: 1,
        cooling: 1.1 + Math.random() * 1.3,
      });
    }
  }

  /** Lets them fly on. Says whether any are left. */
  move(seconds: number): boolean {
    this.all = this.all.filter((spark) => (spark.life -= seconds * spark.cooling) > 0);
    for (const spark of this.all) {
      spark.vy += GRAVITY * seconds;
      spark.vx *= 1 - seconds * 1.2;
      spark.x += spark.vx * seconds;
      spark.y += spark.vy * seconds;
    }
    return this.all.length > 0;
  }

  /** Whether any of them is between these two heights. */
  between(top: number, bottom: number): boolean {
    return this.all.some(({ y, vy }) => y > top - 20 && y - vy * 0.022 < bottom + 20);
  }

  draw(c: CanvasRenderingContext2D, dark: boolean) {
    c.lineCap = "round";
    for (const { x, y, vx, vy, life } of this.all) {
      c.globalAlpha = Math.min(life * 1.6, 1);
      c.strokeStyle = heatColor(0.35 + life * 0.65, dark);
      c.lineWidth = 0.8 + life * 1.3;
      c.beginPath();
      c.moveTo(x, y);
      c.lineTo(x - vx * 0.022, y - vy * 0.022);
      c.stroke();
    }
    c.globalAlpha = 1;
  }
}
