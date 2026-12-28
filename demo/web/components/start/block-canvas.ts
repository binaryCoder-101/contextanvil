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
 * elements would make a phone stutter, and it only runs while something moves. The two pictures
 * of the start page, the press and the six steps, say where the blocks go and add their own marks.
 */
export abstract class BlockCanvas {
  protected readonly blocks: Block[];
  protected readonly context: CanvasRenderingContext2D | null;
  protected width = 0;
  protected height = 0;
  protected hovered = -1;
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
  /** Moves what the subclass adds. True as long as something still moves. */
  protected abstract step(seconds: number): boolean;
  /** Draws what the subclass adds, over the blocks. */
  protected abstract decorate(context: CanvasRenderingContext2D): void;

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

  /** The block at this point, or -1. It is drawn brighter. */
  itemAt(x: number, y: number): number {
    const found = this.blocks.findIndex(
      (b) => x >= b.x - 1 && x <= b.x + b.width + 1 && y >= b.y && y <= b.y + b.height,
    );
    if (found !== this.hovered) {
      this.hovered = found;
      this.start();
    }
    return found;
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
    const more = this.step(seconds);
    this.draw();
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

  private draw() {
    const c = this.context;
    if (!c) return;
    c.clearRect(0, 0, this.width, this.height);
    this.blocks.forEach((block, i) => {
      if (block.alpha < 0.01) return;
      const radius = Math.min(3, block.width / 3);
      const lit = i === this.hovered;
      c.beginPath();
      c.roundRect(block.x, block.y, Math.max(block.width, 0.75), block.height, radius);
      c.globalAlpha = lit ? 1 : block.alpha;
      c.fillStyle = this.color(lit ? "foreground" : block.color);
      c.fill();
      if (block.heat > 0) {
        c.globalAlpha = block.heat;
        c.fillStyle = this.color("spark");
        c.fill();
      }
    });
    c.globalAlpha = 1;
    this.decorate(c);
    c.globalAlpha = 1;
  }
}
