import type { Section } from "@/lib/api";
import { heatColor, isDark, metal, Sparks } from "@/lib/forge";
import hero from "@/lib/hero.json";
import { MAX_PRESS, type PressRun, partsOf, runAt, SCALE, STEP, toSticks } from "@/lib/press";

/** Heights in pixels. The first row is the prompt, the second one is what was left out. */
export const BAR = { top: 40, height: 76 };
export const REST = { top: 172, height: 20 };
export const CANVAS_HEIGHT = 196;
/** Room around the drawing for sparks and glow: over it, and on its left and right. */
export const AIR = { top: 64, side: 20 };

/** The part of its place that a stick fills. The rest is air. */
const FILL = 0.58;
/** Everything the app has, before the press comes down. */
const WHOLE: PressRun = {
  budget: hero.before,
  after: hero.before,
  kept: "1".repeat(hero.items.length),
  short: {},
};
/** How the page opens: the whole prompt stands there for a moment, then the press comes down. */
const OPENING = { wait: 950, fall: 780 };
const FALL = 1500;

interface Stick {
  section: Section;
  /** 0 is a dot, 1 is a whole stick. */
  level: number;
  speed: number;
  /** 1 was just struck, 0 is cold. */
  heat: number;
  /** Seconds until it starts to grow. */
  wait: number;
}
interface Row {
  top: number;
  height: number;
  alpha: number;
  sticks: Stick[];
  /** The sections of the sticks that should be there, from the left. */
  wanted: Section[];
}
/** A stick that was pushed out of the prompt, on its way down to what is left out. */
interface Falling {
  section: Section;
  x: number;
  y: number;
  vx: number;
  vy: number;
  angle: number;
  spin: number;
}
/** The part of the prompt under the pointer, and the middle of its sticks. */
export interface Pointed {
  section: Section;
  kept: boolean;
  x: number;
}
interface Glide {
  from: number;
  to: number;
  begin: number;
  ms: number;
  /** How hard the press arrives: 0 is not at all, 1 is the blow at the beginning. */
  power: number;
}

/**
 * The prompt as a row of hot metal sticks, all of them worth the same number of tokens. The press
 * heats what it meets and pushes out what no longer fits. Frames are drawn only as long as something
 * changes. The light that runs along the sticks all the time is an element over the canvas instead.
 */
export class PressCanvas {
  private readonly context: CanvasRenderingContext2D | null;
  private readonly watchers: { disconnect(): void }[];
  private readonly colors = new Map<string, string>();
  private readonly fills = new Map<string, CanvasGradient>();
  private readonly sparks = new Sparks();
  private readonly rows: Row[] = [
    { ...BAR, alpha: 1, sticks: [], wanted: [] },
    { ...REST, alpha: 0.55, sticks: [], wanted: [] },
  ];
  private falling: Falling[] = [];
  private width = 0;
  private pitch = 1;
  /** Where the press is, in tokens. */
  private place: number;
  private run: PressRun | null = null;
  private counted: PressRun | null = null;
  private glide: Glide | null = null;
  private held = false;
  private opened: boolean;
  private dark = true;
  /** How far the wave of the last blow has come along the sticks. */
  private shock = Infinity;
  private pointed: Pointed | null = null;
  private frame = 0;
  private last = 0;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    budget: number,
    private readonly calm: boolean,
    private readonly on: {
      /** The place of the press in percent of the width, whenever it moves. */
      place: (percent: number) => void;
      /** The run that belongs to this place, whenever it is another one. */
      run: (run: PressRun) => void;
      /** The press has arrived. */
      blow: (power: number) => void;
      /** The number of tokens that one stick stands for, and its share of the width in pixels. */
      unit: (tokens: number, pitch: number) => void;
      /** Where the last stick of the prompt ends, in percent of the width. */
      end: (percent: number) => void;
    },
  ) {
    this.context = canvas.getContext("2d");
    this.place = budget;
    this.opened = calm;
    this.run = runAt(budget);
    const size = new ResizeObserver(() => this.resize());
    size.observe(canvas);
    const theme = new MutationObserver(() => {
      this.colors.clear();
      this.fills.clear();
      this.dark = isDark();
      this.start();
    });
    theme.observe(document.documentElement, { attributeFilter: ["class"] });
    this.watchers = [size, theme];
    this.dark = isDark();
  }

  destroy() {
    cancelAnimationFrame(this.frame);
    this.frame = -1;
    this.watchers.forEach((w) => w.disconnect());
  }

  /** The first blow: the whole prompt appears, and the press comes down to the budget. */
  open() {
    if (this.opened) return;
    this.opened = true;
    const to = this.place;
    this.moveTo(WHOLE.budget);
    for (const { sticks } of this.rows) {
      sticks.forEach((stick, i) =>
        Object.assign(stick, { level: 0, speed: 0, heat: 1, wait: i * 0.0075 }),
      );
    }
    const begin = performance.now() + OPENING.wait;
    this.glide = { from: WHOLE.budget, to, begin, ms: OPENING.fall, power: 1 };
    this.start();
  }

  /** Skips the rest of the way, for a visitor who pauses the page. */
  finish() {
    this.opened = true;
    if (!this.glide) return this.start();
    const { to } = this.glide;
    this.glide = null;
    this.moveTo(to);
  }

  /** Glides to a budget. Does nothing while a hand holds the press. */
  glideTo(budget: number, ms: number, power = 0) {
    if (this.held || budget === (this.glide?.to ?? this.place)) return;
    this.opened = true;
    if (this.calm) return this.moveTo(budget);
    this.glide = { from: this.place, to: budget, begin: performance.now(), ms, power };
    this.start();
  }

  /** Follows a hand: at once, and to every pixel between two budgets as well. */
  hold(tokens: number) {
    this.held = true;
    this.opened = true;
    this.glide = null;
    this.moveTo(tokens);
  }
  release(budget: number) {
    this.held = false;
    this.glideTo(budget, 160, 0.3);
  }
  get at() {
    return this.place;
  }

  /** What is at this point of the canvas. Its sticks stay bright while the others fade. */
  point(canvasX: number, canvasY: number): Pointed | null {
    const [x, y] = [canvasX - AIR.side, canvasY - AIR.top];
    const row = this.rows.find(({ top, height }) => y >= top - 6 && y <= top + height + 6);
    const section = x < 0 ? undefined : row?.wanted[Math.floor(x / this.pitch)];
    let found: Pointed | null = null;
    if (row && section) {
      const middle = (row.wanted.indexOf(section) + row.wanted.lastIndexOf(section) + 1) / 2;
      found = { section, kept: row === this.rows[0], x: middle * this.pitch };
    }
    const same = found?.section === this.pointed?.section && found?.kept === this.pointed?.kept;
    if (same) return this.pointed;
    this.pointed = found;
    this.start();
    return found;
  }

  private moveTo(tokens: number) {
    const way = tokens - this.place;
    this.place = tokens;
    this.on.place((tokens / SCALE) * 100);
    const run = tokens > MAX_PRESS + STEP ? WHOLE : runAt(Math.floor(tokens / STEP + 1e-6) * STEP);
    if (run !== this.run) {
      this.run = run;
      this.on.run(run);
    }
    this.count();
    if (!this.calm && this.width && Math.abs(way) > SCALE / 2000) this.grind(way);
    this.start();
  }

  /** The press rubs over the metal: sparks fly away from the side it goes to. */
  private grind(way: number) {
    const x = this.lineX();
    const pixels = (Math.abs(way) / SCALE) * this.width;
    const count = Math.min(Math.floor(pixels / 7 + Math.random()), 5);
    this.sparks.throw(x, BAR.top + Math.random() * BAR.height, count, 300, -Math.sign(way));
  }
  private lineX() {
    return (this.place / SCALE) * this.width;
  }

  /** Which sticks belong to the budget at the press, rounded down, so none is beyond the line. */
  private count() {
    const { run } = this;
    if (!run || run === this.counted || !this.width) return;
    this.counted = run;
    const unit = (SCALE * this.pitch) / this.width;
    const left = hero.before - run.after;
    const counts = [Math.floor(run.after / unit), Math.ceil(left / unit)];
    this.rows.forEach((row, i) => {
      const before = row.wanted;
      row.wanted = left === 0 && i === 1 ? [] : toSticks(partsOf(run, i === 0), counts[i] ?? 0);
      if (this.calm || i === 1) return;
      row.sticks.forEach((stick, at) => {
        const [had, has] = [before[at], row.wanted[at]];
        if (had && !has) this.push(stick, at);
        else if (has && has !== had) stick.heat = had ? 0.55 : 1;
      });
    });
    this.on.end((((this.rows[0]?.wanted.length ?? 0) * this.pitch) / this.width) * 100);
  }

  /** Pushes a stick out of the prompt. It falls down to the others that were left out. */
  private push(stick: Stick, at: number) {
    if (stick.level > 0.4 && this.falling.length < 90) {
      this.falling.push({
        section: stick.section,
        x: (at + 0.5) * this.pitch,
        y: BAR.top + BAR.height / 2,
        vx: 20 + Math.random() * 90,
        vy: -60 - Math.random() * 190,
        angle: 0,
        spin: (Math.random() - 0.3) * 7,
      });
    }
    Object.assign(stick, { level: 0, speed: 0, heat: 0 });
  }

  private resize() {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    const { clientWidth, clientHeight } = this.canvas;
    this.canvas.width = Math.round(clientWidth * ratio);
    this.canvas.height = Math.round(clientHeight * ratio);
    this.context?.setTransform(ratio, 0, 0, ratio, AIR.side * ratio, AIR.top * ratio);
    this.fills.clear();
    this.width = Math.max(clientWidth - 2 * AIR.side, 0);
    const places = Math.round(this.width / (this.width < 500 ? 7 : 10.5));
    this.pitch = this.width / places;
    this.on.unit(SCALE / places, this.pitch);
    this.counted = null;
    this.rows.forEach((row) => (row.sticks = []));
    this.count();
    for (const row of this.rows) {
      row.sticks = Array.from({ length: places }, (_, i) => ({
        section: row.wanted[i] ?? "query",
        level: row.wanted[i] && this.opened ? 1 : 0,
        speed: 0,
        heat: 0,
        // Before the opening nothing grows. `open` gives each stick its turn.
        wait: this.opened ? 0 : Infinity,
      }));
    }
    this.start();
  }

  private start() {
    if (this.frame || !this.width) return;
    this.last = performance.now();
    this.frame = requestAnimationFrame(this.tick);
  }

  private readonly tick = (now: number) => {
    const seconds = Math.min(Math.max(now - this.last, 0) / 1000, 0.05);
    this.last = now;
    if (this.glide) this.advance(this.glide, now);
    const busy = [
      this.grow(seconds),
      this.spread(seconds),
      this.fall(seconds),
      this.draw(seconds),
    ].some(Boolean);
    this.frame = busy || this.glide ? requestAnimationFrame(this.tick) : 0;
  };

  private advance({ from, to, begin, ms, power }: Glide, now: number) {
    const t = Math.min(Math.max((now - begin) / ms, 0), 1);
    // The first blow falls faster and faster. All others start and end softly.
    const soft = t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
    if (t === 1) this.glide = null;
    if (t > 0) this.moveTo(from + (to - from) * (power === 1 ? t ** 3 : soft));
    if (t === 1 && power > 0) this.blow(power);
  }

  private blow(power: number) {
    this.shock = 0;
    this.sparks.throw(this.lineX(), BAR.top + 6, Math.round(34 * power), 460, 0.2);
    this.sparks.throw(this.lineX(), BAR.top + BAR.height, Math.round(14 * power), 300, -0.3);
    this.on.blow(power);
  }

  private grow(seconds: number): boolean {
    let growing = false;
    for (const { sticks, wanted } of this.rows) {
      sticks.forEach((stick, i) => {
        stick.heat = Math.max(stick.heat - seconds * 1.25, 0);
        growing ||= stick.heat > 0;
        const section = wanted[i];
        // One that leaves keeps its color while it shrinks.
        if (section) stick.section = section;
        const goal = section ? 1 : 0;
        if (this.calm) stick.level = goal;
        if (stick.level === goal && stick.speed === 0) return;
        if (stick.wait === Infinity) return;
        growing = true;
        stick.wait -= seconds;
        if (stick.wait > 0) return;
        // A spring: it shoots a little over its height and swings back.
        stick.speed += ((goal - stick.level) * 300 - stick.speed * 19) * seconds;
        stick.level = Math.max(stick.level + stick.speed * seconds, 0);
        if (Math.abs(goal - stick.level) < 0.004 && Math.abs(stick.speed) < 0.05)
          Object.assign(stick, { level: goal, speed: 0 });
      });
    }
    return growing;
  }

  /** The wave of a blow runs through the metal, away from the press. */
  private spread(seconds: number): boolean {
    if (this.shock >= this.width) return false;
    const before = this.shock;
    this.shock += seconds * 1500;
    const press = this.lineX();
    this.rows[0]?.sticks.forEach((stick, i) => {
      const away = press - (i + 0.5) * this.pitch;
      if (away < before - 8 || away > this.shock || stick.level === 0) return;
      stick.heat = Math.max(stick.heat, 1 - 0.75 * (away / Math.max(press, 1)));
      stick.speed += 3.2;
    });
    return true;
  }

  private fall(seconds: number): boolean {
    const floor = REST.top + REST.height / 2;
    this.falling = this.falling.filter((piece) => {
      piece.vy += FALL * seconds;
      piece.x += piece.vx * seconds;
      piece.y += piece.vy * seconds;
      piece.angle += piece.spin * seconds;
      return piece.y < floor;
    });
    return this.falling.length > 0;
  }

  private color(name: string): string {
    let color = this.colors.get(name);
    if (color === undefined) {
      color = getComputedStyle(this.canvas).getPropertyValue(`--${name}`).trim();
      this.colors.set(name, color);
    }
    return color;
  }

  /** The color of a section as round metal: lighter on top, darker at the bottom. */
  private fill(c: CanvasRenderingContext2D, section: Section, top: number, height: number) {
    const key = `${section} ${top} ${height}`;
    let fill = this.fills.get(key);
    if (!fill) {
      const color = this.color(`section-${section}`);
      fill = c.createLinearGradient(0, top, 0, top + height);
      fill.addColorStop(0, metal(color, 0.42));
      fill.addColorStop(0.4, color);
      fill.addColorStop(1, metal(color, this.dark ? -0.38 : -0.16));
      this.fills.set(key, fill);
    }
    return fill;
  }

  private draw(seconds: number): boolean {
    const c = this.context;
    if (!c) return false;
    c.clearRect(-AIR.side, -AIR.top, this.width + 2 * AIR.side, CANVAS_HEIGHT + AIR.top);
    this.rows.forEach((row, r) => this.drawRow(c, row, r === 0));
    this.drawFalling(c);
    c.globalAlpha = 1;
    const flying = this.sparks.move(seconds);
    this.sparks.draw(c, this.dark);
    return flying;
  }

  private drawRow(c: CanvasRenderingContext2D, row: Row, kept: boolean) {
    const size = this.pitch * FILL;
    const middle = row.top + row.height / 2;
    const pill = (i: number, height: number, more = 0) => {
      const width = size + more;
      c.beginPath();
      const x = (i + 0.5) * this.pitch - width / 2;
      c.roundRect(x, middle - (height + more) / 2, width, height + more, width / 2);
      c.fill();
    };
    const { pointed } = this;
    row.sticks.forEach(({ section, level, heat }, i) => {
      if (kept && level < 1) {
        c.globalAlpha = 0.13;
        c.fillStyle = this.color("foreground");
        pill(i, size);
      }
      if (level <= 0.01) return;
      const faded = pointed && (pointed.section !== section || pointed.kept !== kept) ? 0.3 : 1;
      const alpha = row.alpha * Math.min(level * 2, 1) * faded;
      const height = size + (row.height - size) * level;
      // The metal next to the press never gets quite cold.
      const near = kept ? Math.max(1 - (row.wanted.length - 1 - i) / 7, 0) * 0.3 : 0;
      const hot = kept ? Math.max(heat, near) : heat * 0.6;
      if (hot > 0.02) {
        c.globalAlpha = alpha * hot * (this.dark ? 0.3 : 0.22);
        c.fillStyle = heatColor(0.35 + hot * 0.4, this.dark);
        pill(i, height, 9);
      }
      c.globalAlpha = alpha;
      c.fillStyle = this.fill(c, section, row.top, row.height);
      pill(i, height);
      if (hot > 0.02) {
        c.globalAlpha = alpha * Math.min(hot * 1.15, 1);
        c.fillStyle = heatColor(0.3 + hot * 0.7, this.dark);
        pill(i, height);
      }
    });
  }

  private drawFalling(c: CanvasRenderingContext2D) {
    const size = this.pitch * FILL;
    const start = BAR.top + BAR.height / 2;
    for (const { section, x, y, angle } of this.falling) {
      const way = Math.max((y - start) / (REST.top - start), 0);
      const height = BAR.height + (REST.height - BAR.height) * Math.min(way, 1);
      c.save();
      c.translate(x, y);
      c.rotate(angle * (1 - way * 0.6));
      c.globalAlpha = 1 - 0.55 * way;
      c.fillStyle = this.color(`section-${section}`);
      c.beginPath();
      c.roundRect(-size / 2, -height / 2, size, height, size / 2);
      c.fill();
      c.restore();
    }
  }
}
