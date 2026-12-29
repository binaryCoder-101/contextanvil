import { isDark, Sparks } from "@/lib/forge";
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
  private readonly sparks = new Sparks();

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
    if (!this.calm) this.hammer(stage);
    this.aim();
  }

  /** Each step is a blow: the metal glows, most of all near the followed item. */
  private hammer(stage: StepName) {
    const followed = this.blocks[HERO_ITEM];
    if (!followed) return;
    const x = followed.x + followed.width / 2;
    const y = followed.y + followed.height / 2;
    this.blocks.forEach((block, i) => {
      const away = Math.hypot(block.x - x, block.y - y) / Math.max(this.width, 1);
      const stays = stage !== "allocate" || RUN.kept[i] === "1" || i === GHOST;
      block.heat = stays ? Math.max(1 - away * 1.1, 0.35) : 0;
    });
    this.sparks.throw(x, y, 26, 420);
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
        return this.sticks(
          ITEMS.map((_, i) => i),
          0.34,
        );
      case "order":
        return this.sticks(hero.order, 0);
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
      const size = (cell - Math.min(8, cell * 0.26)) * share;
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

  /** One stick per item, as tall as it has tokens: a row of what is kept, and below it the rest. */
  private sticks(order: readonly number[], restAlpha: number): Place[] {
    const kept = order.filter((i) => RUN.kept[i] === "1");
    const rest = ITEMS.flatMap((_, i) => (RUN.kept[i] === "1" ? [] : [i]));
    const pitch = (this.width - 2 * EDGE) / kept.length;
    const width = pitch * 0.58;
    const places: Place[] = [];
    const row = (items: number[], middle: number, tallest: number, alpha: number) =>
      items.forEach((i, at) => {
        const tokens = sizeIn(RUN, i) || (ITEMS[i]?.tokens ?? 0);
        const height = Math.max((tokens / LARGEST) * tallest * this.height, width);
        const x = EDGE + at * pitch + (pitch - width) / 2;
        places[i] = { x, y: middle * this.height - height / 2, width, height, alpha };
      });
    row(kept, restAlpha ? 0.3 : 0.45, 0.5, 1);
    row(rest.slice(0, kept.length), 0.72, 0.2, restAlpha);
    row(rest.slice(kept.length), 0.92, 0.2, restAlpha);
    return places;
  }

  protected decorate(c: CanvasRenderingContext2D, seconds: number): boolean {
    const block = this.blocks[HERO_ITEM];
    if (!block) return false;
    this.onMove(block, this.width);
    c.strokeStyle = this.color("foreground");
    c.lineWidth = 1.5;
    c.beginPath();
    c.roundRect(block.x - 3, block.y - 3, block.width + 6, block.height + 6, 9);
    c.stroke();
    const flying = this.sparks.move(seconds);
    this.sparks.draw(c, isDark());
    return flying;
  }
}

/** A square whose area stands for the item's tokens. */
const bySize = (i: number) => Math.sqrt((ITEMS[i]?.tokens ?? 0) / LARGEST);
