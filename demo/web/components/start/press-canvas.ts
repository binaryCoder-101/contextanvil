import { ITEMS, type PressRun, SCALE, sizeIn } from "@/lib/press";
import { BlockCanvas, type Place } from "./block-canvas";

/** Heights in pixels. The first bar is the prompt, the second one is what was left out. */
export const BAR = { top: 40, height: 104 };
export const REST = { top: 196, height: 36 };
export const CANVAS_HEIGHT = 236;

const GAP = 1;
const MAX_SPARKS = 140;

interface Spark {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
}

/** The prompt as a bar of metal, cut where the budget is, with sparks where pieces come off. */
export class PressCanvas extends BlockCanvas {
  private sparks: Spark[] = [];
  /** Where the press is, in tokens. It glides to the budget of the run. */
  private place: number;

  constructor(
    canvas: HTMLCanvasElement,
    private run: PressRun,
    calm: boolean,
    /** Called with the place of the press in percent of the width, while it moves. */
    private readonly onPlace: (percent: number) => void,
  ) {
    super(
      canvas,
      ITEMS.map((item) => `section-${item.section}`),
      calm,
    );
    this.place = run.budget;
  }

  press(run: PressRun) {
    if (run === this.run) return;
    const before = this.run;
    this.run = run;
    if (this.calm) {
      this.place = run.budget;
      this.onPlace((this.place / SCALE) * 100);
    } else {
      let lost = 0;
      this.blocks.forEach((block, i) => {
        if (before.kept[i] === run.kept[i]) return;
        block.heat = run.kept[i] === "0" ? 1 : 0.5;
        if (run.kept[i] === "0") lost += ITEMS[i]?.tokens ?? 0;
      });
      if (lost > 0) this.strike(Math.min(5 + lost / 14, 34));
    }
    this.aim();
  }

  /** Side by side in one of the two bars. */
  protected layout(): Place[] {
    const scale = this.width / SCALE;
    let inPrompt = 0;
    let leftOut = 0;
    return ITEMS.map((item, i) => {
      const size = sizeIn(this.run, i);
      const kept = size > 0;
      const tokens = kept ? size : item.tokens;
      const x = (kept ? inPrompt : leftOut) * scale;
      if (kept) inPrompt += tokens;
      else leftOut += tokens;
      const { top: y, height } = kept ? BAR : REST;
      return { x, y, width: Math.max(tokens * scale - GAP, 0.5), height, alpha: kept ? 1 : 0.32 };
    });
  }

  protected step(seconds: number): boolean {
    const away = this.run.budget - this.place;
    if (away !== 0) {
      this.place += Math.abs(away) < 1 ? away : away * (1 - Math.exp(-seconds * 16));
      this.onPlace((this.place / SCALE) * 100);
    }
    for (const spark of this.sparks) {
      spark.vy += 900 * seconds;
      spark.x += spark.vx * seconds;
      spark.y += spark.vy * seconds;
      spark.life -= seconds;
    }
    this.sparks = this.sparks.filter((s) => s.life > 0);
    return away !== 0 || this.sparks.length > 0;
  }

  protected decorate(c: CanvasRenderingContext2D) {
    // Light from above and shade below, only where there is metal.
    const shine = c.createLinearGradient(0, BAR.top, 0, BAR.top + BAR.height);
    shine.addColorStop(0, "rgb(255 255 255 / 26%)");
    shine.addColorStop(0.35, "rgb(255 255 255 / 0%)");
    shine.addColorStop(1, "rgb(0 0 0 / 28%)");
    c.globalCompositeOperation = "source-atop";
    c.fillStyle = shine;
    c.fillRect(0, BAR.top, this.width, BAR.height);
    c.globalCompositeOperation = "source-over";
    c.strokeStyle = this.color("spark");
    c.lineWidth = 1.5;
    c.lineCap = "round";
    for (const s of this.sparks) {
      c.globalAlpha = Math.min(1, s.life * 2.5);
      c.beginPath();
      c.moveTo(s.x, s.y);
      c.lineTo(s.x - s.vx * 0.02, s.y - s.vy * 0.02);
      c.stroke();
    }
  }

  private strike(count: number) {
    const x = (this.place / SCALE) * this.width;
    for (let i = 0; i < count && this.sparks.length < MAX_SPARKS; i++) {
      this.sparks.push({
        x,
        y: BAR.top + Math.random() * BAR.height,
        vx: 60 + Math.random() * 340,
        vy: -230 + Math.random() * 290,
        life: 0.35 + Math.random() * 0.55,
      });
    }
  }
}
