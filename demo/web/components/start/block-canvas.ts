import { heatColor, isDark } from "@/lib/forge";

/** Where a block should be. Moving there is the canvas's job. */
export interface Place {
  x: number;
  y: number;
  width: number;
  height: number;
  alpha: number;
}
export interface Block extends Place {
  /** The name of the CSS variable with its color, without the dashes. */
  color: string;
  /** 1 is glowing hot, 0 is cold. */
  heat: number;
}

/**
 * Many blocks that glide to new places. It is a canvas because more than a hundred moving page
 * elements would make a phone stutter, and it only runs while something moves. `ForgeCanvas` says
 * where the blocks go and adds its own marks.
 */
export abstract class BlockCanvas {
  protected readonly blocks: Block[];
  protected readonly context: CanvasRenderingContext2D | null;
  protected width = 0;
  protected height = 0;
  private targets: Place[] = [];
  private readonly colors = new Map<string, string>();
  private readonly watchers: { disconnect(): void }[];
  private frame = 0;
  private last = 0;

  constructor(
    protected readonly canvas: HTMLCanvasElement,
    colors: string[],
    protected readonly calm: boolean,
  ) {
    this.context = canvas.getContext("2d");
    this.blocks = colors.map((color) => ({
      ...{ x: 0, y: 0, width: 0, height: 0, alpha: 0 },
      color,
      heat: 0,
    }));
    const size = new ResizeObserver(() => this.resize());
    size.observe(canvas);
    const theme = new MutationObserver(() => {
      this.colors.clear();
      this.start();
    });
    theme.observe(document.documentElement, { attributeFilter: ["class"] });
    this.watchers = [size, theme];
  }

  /** The place of every block, in the order of the colors. */
  protected abstract layout(): Place[];
  /** Draws what the subclass adds, over the blocks. Says whether that is still moving. */
  protected abstract decorate(context: CanvasRenderingContext2D, seconds: number): boolean;

  protected color(name: string): string {
    let color = this.colors.get(name);
    if (color === undefined) {
      color = getComputedStyle(this.canvas).getPropertyValue(`--${name}`).trim();
      this.colors.set(name, color);
    }
    return color;
  }

  /** Call this when `layout` has a new answer. */
  protected aim() {
    this.targets = this.layout();
    if (this.calm) this.arrive();
    this.start();
  }

  destroy() {
    cancelAnimationFrame(this.frame);
    this.frame = -1;
    this.watchers.forEach((w) => w.disconnect());
  }

  private resize() {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    this.width = this.canvas.clientWidth;
    this.height = this.canvas.clientHeight;
    this.canvas.width = Math.round(this.width * ratio);
    this.canvas.height = Math.round(this.height * ratio);
    this.context?.setTransform(ratio, 0, 0, ratio, 0, 0);
    this.targets = this.layout();
    this.arrive();
    this.start();
  }

  private arrive() {
    this.blocks.forEach((block, i) => Object.assign(block, this.targets[i], { heat: 0 }));
  }

  private start() {
    if (this.frame || !this.width) return;
    this.last = performance.now();
    this.frame = requestAnimationFrame(this.tick);
  }

  private readonly tick = (now: number) => {
    const seconds = Math.min((now - this.last) / 1000, 0.05);
    this.last = now;
    const moving = this.glide(seconds);
    const more = this.draw(seconds);
    this.frame = moving || more ? requestAnimationFrame(this.tick) : 0;
  };

  private glide(seconds: number): boolean {
    let moving = false;
    this.blocks.forEach((block, i) => {
      const target = this.targets[i];
      if (!target) return;
      block.heat = Math.max(0, block.heat - seconds * 1.4);
      const rest =
        Math.abs(target.x - block.x) +
        Math.abs(target.y - block.y) +
        Math.abs(target.width - block.width) +
        Math.abs(target.height - block.height) +
        Math.abs(target.alpha - block.alpha) * 50;
      if (rest < 0.15) {
        Object.assign(block, target);
        moving ||= block.heat > 0;
        return;
      }
      moving = true;
      // Neighbours are not equally fast, so they flow instead of marching. Up and down is slower.
      const speed = 7 + (i % 6) * 0.7;
      const across = 1 - Math.exp(-seconds * speed);
      const down = 1 - Math.exp(-seconds * speed * 0.7);
      block.x += (target.x - block.x) * across;
      block.width += (target.width - block.width) * across;
      block.y += (target.y - block.y) * down;
      block.height += (target.height - block.height) * down;
      block.alpha += (target.alpha - block.alpha) * down;
    });
    return moving;
  }

  private draw(seconds: number): boolean {
    const c = this.context;
    if (!c) return false;
    const dark = isDark();
    c.clearRect(0, 0, this.width, this.height);
    this.blocks.forEach(({ x, y, width, height, alpha, color, heat }) => {
      if (alpha < 0.01) return;
      // Narrow ones are pills, wide ones have soft corners.
      const round = Math.min(Math.min(width, height) / 2, 5);
      if (heat > 0.05) {
        c.globalAlpha = alpha * heat * 0.3;
        c.fillStyle = heatColor(0.3 + heat * 0.4, dark);
        c.beginPath();
        c.roundRect(x - 4, y - 4, width + 8, height + 8, round + 4);
        c.fill();
      }
      c.beginPath();
      c.roundRect(x, y, width, height, round);
      c.globalAlpha = alpha;
      c.fillStyle = this.color(color);
      c.fill();
      if (heat > 0) {
        c.globalAlpha = alpha * Math.min(heat * 1.2, 1);
        c.fillStyle = heatColor(0.25 + heat * 0.75, dark);
        c.fill();
      }
      // The light falls from above and catches the upper edge of each piece.
      const edge = Math.min(height * 0.2, 2);
      c.globalAlpha = alpha * 0.4;
      c.fillStyle = "#fff";
      c.beginPath();
      c.roundRect(x + round * 0.6, y, Math.max(width - round * 1.2, 0), edge, edge / 2);
      c.fill();
    });
    c.globalAlpha = 1;
    const more = this.decorate(c, seconds);
    c.globalAlpha = 1;
    return more;
  }
}
