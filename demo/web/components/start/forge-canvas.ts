import hero from "@/lib/hero.json";
import { ITEMS, runAt, sizeIn } from "@/lib/press";
import { BlockCanvas, type Place } from "./block-canvas";

export const STEP_NAMES = ["normalize", "count", "score", "variants", "allocate", "order"] as const;
export type StepName = (typeof STEP_NAMES)[number];

/** The one item the picture follows. */
export const HERO_ITEM = ITEMS.findIndex((item) => item.name === hero.minified.name);
/** The short version of that item. It hides behind the item until the step "variants". */
const GHOST = ITEMS.length;
/** Room for the line around the followed item. */
const EDGE = 4;
const RUN = runAt(hero.budget);
const LARGEST = Math.max(...ITEMS.map((item) => item.tokens));

/** All items of the example, placed by what each of the six steps knows about them. */
export class ForgeCanvas extends BlockCanvas {
  private stage: StepName = "normalize";

  constructor(
    canvas: HTMLCanvasElement,
    calm: boolean,
    /** Called with the place of the followed item, while anything moves. */
    private readonly onMove: (place: Place, width: number) => void,
  ) {
    super(
      canvas,
      [...ITEMS.map((_, i) => (i === HERO_ITEM ? "hot" : `section-${ITEMS[i]?.section}`)), "hot"],
      calm,
    );
  }

  show(stage: StepName) {
    if (stage === this.stage) return;
    this.stage = stage;
    if (!this.calm && stage === "allocate") {
      this.blocks.forEach((block, i) => {
        if (RUN.kept[i] === "1") block.heat = 0.6;
      });
    }
    this.aim();
  }

  protected layout(): Place[] {
    const places = this.places();
    const followed = places[HERO_ITEM];
    if (followed && places.length === GHOST) places.push({ ...followed, alpha: 0 });
    return places;
  }

  private places(): Place[] {
    switch (this.stage) {
      case "normalize":
        return this.grid(0, () => ({ share: 1, alpha: 0.9 }));
      case "count":
        return this.grid(0, (i) => ({ share: bySize(i), alpha: 0.9 }));
      case "score":
        return this.grid(0, (i) => ({
          share: bySize(i),
          alpha: 0.1 + 0.9 * (ITEMS[i]?.score ?? 0),
        }));
      case "variants":
        return this.variants();
      case "allocate":
        return this.bars(
          ITEMS.map((_, i) => i),
          0.34,
        );
      case "order":
        return this.bars(hero.order, 0);
    }
  }

  /** A square for every item, all in cells of the same size, from `top` to the bottom. */
  private grid(top: number, look: (index: number) => { share: number; alpha: number }): Place[] {
    const height = this.height - top;
    let columns = 1;
    while ((this.width / columns) * Math.ceil(ITEMS.length / columns) > height) columns++;
    const cell = this.width / columns;
    return ITEMS.map((_, i) => {
      const { share, alpha } = look(i);
      const size = (cell - Math.min(6, cell * 0.2)) * share;
      return {
        x: (i % columns) * cell + (cell - size) / 2,
        y: top + Math.floor(i / columns) * cell + (cell - size) / 2,
        width: size,
        height: size,
        alpha,
      };
    });
  }

  /** The followed item twice, whole and shortened, as long as their tokens. */
  private variants(): Place[] {
    const { before, after } = hero.minified;
    const width = this.width - 2 * EDGE;
    const top = this.height * 0.62;
    const places = this.grid(top, (i) => ({ share: bySize(i), alpha: 0.16 }));
    const row = { x: EDGE, height: this.height * 0.14, alpha: 1 };
    places[HERO_ITEM] = { ...row, y: this.height * 0.14, width };
    places.push({ ...row, y: this.height * 0.4, width: (width * after) / before });
    return places;
  }

  /** What is kept fills the width, which is the budget. The rest lies below in rows. */
  private bars(order: readonly number[], restAlpha: number): Place[] {
    const scale = this.width / hero.budget;
    const bar = { y: this.height * 0.14, height: this.height * (restAlpha ? 0.36 : 0.62) };
    const places: Place[] = [];
    let x = 0;
    for (const i of order) {
      if (RUN.kept[i] !== "1") continue;
      const width = sizeIn(RUN, i) * scale;
      places[i] = { x, ...bar, width: Math.max(width - 1, 0.5), alpha: 1 };
      x += width;
    }
    const row = this.height * 0.1;
    let [left, top] = [0, this.height * 0.66];
    ITEMS.forEach((item, i) => {
      if (RUN.kept[i] === "1") return;
      const width = item.tokens * scale;
      if (left + width > this.width) [left, top] = [0, top + row + 4];
      const sunk = restAlpha ? 0 : this.height * 0.12;
      places[i] = {
        x: left,
        y: top + sunk,
        width: Math.max(width - 1, 0.5),
        height: row,
        alpha: restAlpha,
      };
      left += width;
    });
    return places;
  }

  protected step(): boolean {
    return false;
  }

  protected decorate(c: CanvasRenderingContext2D) {
    const block = this.blocks[HERO_ITEM];
    if (!block) return;
    this.onMove(block, this.width);
    c.strokeStyle = this.color("foreground");
    c.lineWidth = 1.5;
    c.beginPath();
    c.roundRect(block.x - 2.5, block.y - 2.5, block.width + 5, block.height + 5, 5);
    c.stroke();
  }
}

/** A square whose area stands for the item's tokens. */
const bySize = (i: number) => Math.sqrt((ITEMS[i]?.tokens ?? 0) / LARGEST);
