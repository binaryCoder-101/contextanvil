import type { Section } from "@/lib/api";
import { type PressRun, ITEMS, SCALE, sizeIn } from "@/lib/press";

/** Heights in pixels. The first bar is the prompt, the second one is what was left out. */
export const BAR = { top: 44, height: 96 };
export const REST = { top: 196, height: 40 };
export const CANVAS_HEIGHT = 240;

const GAP = 1;
const MAX_SPARKS = 140;

interface Piece {
  section: Section;
  x: number;
  y: number;
  width: number;
  height: number;
  alpha: number;
  /** 1 is glowing hot, 0 is cold. */
  heat: number;
}
interface Spark {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
}
type Target = Omit<Piece, "section" | "heat">;

/**
 * Draws the pieces of the prompt and moves them when the budget changes. It is a canvas because
 * more than a hundred moving page elements would make a phone stutter. It only runs while
 * something moves.
 */
export class PressCanvas {
  private readonly context: CanvasRenderingContext2D | null;
  private readonly pieces: Piece[];
  private targets: Target[] = [];
  private sparks: Spark[] = [];
  private colors = new Map<string, string>();
  private run: PressRun;
  private width = 0;
  private frame = 0;
  private last = 0;
  private hovered = -1;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    run: PressRun,
    private readonly calm: boolean,
  ) {
    this.context = canvas.getContext("2d");
    this.run = run;
    this.pieces = ITEMS.map(({ section }) => ({
      section,
      x: 0,
      y: BAR.top,
      width: 0,
      height: BAR.height,
      alpha: 1,
      heat: 0,
    }));
    this.readColors();
    this.resize();
  }

  /** The colors come from the page's theme, so call this when the theme changes. */
  readColors() {
    const style = getComputedStyle(this.canvas);
    for (const name of ["system", "history", "docs", "tools", "query"]) {
      this.colors.set(name, style.getPropertyValue(`--section-${name}`));
    }
    for (const name of ["hot", "spark", "foreground"]) {
      this.colors.set(name, style.getPropertyValue(`--${name}`));
    }
    this.start();
  }

  resize() {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    this.width = this.canvas.clientWidth;
    this.canvas.width = Math.round(this.width * ratio);
    this.canvas.height = Math.round(CANVAS_HEIGHT * ratio);
    this.context?.setTransform(ratio, 0, 0, ratio, 0, 0);
    this.aim();
    this.pieces.forEach((piece, i) => Object.assign(piece, this.targets[i]));
    this.start();
  }

  press(run: PressRun) {
    const before = this.run;
    this.run = run;
    this.aim();
    if (this.calm) {
      this.pieces.forEach((piece, i) => Object.assign(piece, this.targets[i]));
    } else {
      let lost = 0;
      this.pieces.forEach((piece, i) => {
        if (before.kept[i] === "1" && run.kept[i] === "0") {
          piece.heat = 1;
          lost += ITEMS[i]?.tokens ?? 0;
        }
      });
      if (lost > 0) this.strike(Math.min(6 + lost / 12, 40));
    }
    this.start();
  }

  /** The item at this point, or -1. */
  itemAt(x: number, y: number): number {
    const found = this.pieces.findIndex(
      (p) => x >= p.x - 1 && x <= p.x + p.width + 1 && y >= p.y && y <= p.y + p.height,
    );
    if (found !== this.hovered) {
      this.hovered = found;
      this.start();
    }
    return found;
  }

  stop() {
    cancelAnimationFrame(this.frame);
    this.frame = 0;
  }

  /** Where every piece should be: side by side in one of the two bars. */
  private aim() {
    const scale = this.width / SCALE;
    let inPrompt = 0;
    let leftOut = 0;
    this.targets = ITEMS.map((item, i) => {
      const size = sizeIn(this.run, i);
      const kept = size > 0;
      const tokens = kept ? size : item.tokens;
      const x = (kept ? inPrompt : leftOut) * scale;
      if (kept) inPrompt += tokens;
      else leftOut += tokens;
      const { top: y, height } = kept ? BAR : REST;
      return { x, y, width: tokens * scale, height, alpha: kept ? 1 : 0.38 };
    });
  }

  private strike(count: number) {
    const x = (this.run.budget / SCALE) * this.width;
    for (let i = 0; i < count && this.sparks.length < MAX_SPARKS; i++) {
      this.sparks.push({
        x,
        y: BAR.top + Math.random() * BAR.height,
        vx: 60 + Math.random() * 380,
        vy: -240 + Math.random() * 300,
        life: 0.35 + Math.random() * 0.55,
      });
    }
  }

  private start() {
    if (this.frame) return;
    this.last = performance.now();
    this.frame = requestAnimationFrame(this.tick);
  }

  private readonly tick = (now: number) => {
    const seconds = Math.min((now - this.last) / 1000, 0.05);
    this.last = now;
    const moving = this.move(seconds);
    this.draw();
    this.frame = moving ? requestAnimationFrame(this.tick) : 0;
  };

  private move(seconds: number): boolean {
    const step = 1 - Math.exp(-seconds * 9);
    const fall = 1 - Math.exp(-seconds * 6);
    let moving = false;
    this.pieces.forEach((piece, i) => {
      const target = this.targets[i];
      if (!target) return;
      const far =
        Math.abs(target.x - piece.x) + Math.abs(target.y - piece.y) + Math.abs(piece.heat) * 10;
      if (far < 0.2 && Math.abs(target.width - piece.width) < 0.05) {
        Object.assign(piece, target, { heat: 0 });
        return;
      }
      moving = true;
      piece.x += (target.x - piece.x) * step;
      piece.width += (target.width - piece.width) * step;
      piece.y += (target.y - piece.y) * fall;
      piece.height += (target.height - piece.height) * fall;
      piece.alpha += (target.alpha - piece.alpha) * fall;
      piece.heat = Math.max(0, piece.heat - seconds * 1.6);
    });
    for (const spark of this.sparks) {
      spark.vy += 900 * seconds;
      spark.x += spark.vx * seconds;
      spark.y += spark.vy * seconds;
      spark.life -= seconds;
    }
    this.sparks = this.sparks.filter((s) => s.life > 0);
    return moving || this.sparks.length > 0;
  }

  private draw() {
    const c = this.context;
    if (!c) return;
    c.clearRect(0, 0, this.width, CANVAS_HEIGHT);
    this.pieces.forEach((piece, i) => {
      const width = Math.max(piece.width - GAP, 0.75);
      c.globalAlpha = i === this.hovered ? 1 : piece.alpha;
      c.fillStyle = this.colors.get(i === this.hovered ? "foreground" : piece.section) ?? "";
      c.fillRect(piece.x, piece.y, width, piece.height);
      if (piece.heat > 0) {
        c.globalAlpha = piece.heat;
        c.fillStyle = this.colors.get("hot") ?? "";
        c.fillRect(piece.x, piece.y, width, piece.height);
      }
    });
    c.strokeStyle = this.colors.get("spark") ?? "";
    c.lineWidth = 1.5;
    for (const s of this.sparks) {
      c.globalAlpha = Math.min(1, s.life * 2.5);
      c.beginPath();
      c.moveTo(s.x, s.y);
      c.lineTo(s.x - s.vx * 0.02, s.y - s.vy * 0.02);
      c.stroke();
    }
    c.globalAlpha = 1;
  }
}
