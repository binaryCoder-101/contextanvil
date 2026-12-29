/**
 * The hexagons behind the pages. All places are in pixels, counted from the middle of the upper edge
 * of an area with hexagons, so they do not depend on its width.
 */

/** How far it is from one cell to the next, and from one row to the next. */
export const COLUMN = 22;
export const ROW = 19;
/**
 * The outline of a cell, around its middle: 17 pixels wide, with round corners. So there are 5
 * pixels of ground between two cells, in all six directions.
 */
export const HEXAGON =
  "M-1.5-8.95A3 3 0 0 1 1.5-8.95L7-5.77A3 3 0 0 1 8.5-3.17V3.17A3 3 0 0 1 7 5.77" +
  "L1.5 8.95A3 3 0 0 1-1.5 8.95L-7 5.77A3 3 0 0 1-8.5 3.17V-3.17A3 3 0 0 1-7-5.77Z";
export interface Place {
  x: number;
  y: number;
}
export interface Cell {
  column: number;
  row: number;
}

/** The middle of a cell. Every second row is moved by half a cell. */
export const cellAt = (column: number, row: number): Place => ({
  x: (column + (row % 2 === 0 ? 0 : 0.5)) * COLUMN,
  y: row * ROW,
});

/** The cell whose middle is nearest to a place. */
export function cellNear({ x, y }: Place): Cell {
  const above = Math.floor(y / ROW);
  const [first, second] = [above, above + 1].map((row) => {
    const column = Math.round(x / COLUMN - (row % 2 === 0 ? 0 : 0.5));
    const middle = cellAt(column, row);
    return { column, row, far: Math.hypot(middle.x - x, middle.y - y) };
  }) as [Cell & { far: number }, Cell & { far: number }];
  const { column, row } = first.far <= second.far ? first : second;
  return { column, row };
}

/**
 * The cells that a blow reaches, the nearest first, with how far away each one is, from 0 to 1. A
 * blow can be `width` wide, like a line of text.
 */
export function cellsAround(blow: Place & { width?: number }, reach: number) {
  const half = (blow.width ?? 0) / 2;
  const found: (Cell & { far: number })[] = [];
  const first = Math.max(Math.ceil((blow.y - reach) / ROW), 0);
  for (let row = first; row * ROW <= blow.y + reach; row++) {
    const from = Math.floor((blow.x - half - reach) / COLUMN);
    const to = Math.ceil((blow.x + half + reach) / COLUMN);
    for (let column = from; column <= to; column++) {
      const { x, y } = cellAt(column, row);
      const aside = Math.max(Math.abs(x - blow.x) - half, 0);
      const far = Math.hypot(aside, y - blow.y) / reach;
      if (far <= 1) found.push({ column, row, far });
    }
  }
  return found.sort((a, b) => a.far - b.far);
}

/**
 * Where a new row of 3 to 9 cells lights up, inside an area of this size. Nothing, if it is too
 * narrow. `random` gives numbers from 0 to 1.
 */
export function placeRun(width: number, height: number, random = Math.random) {
  // Half a cell less, because every second row is moved to the right by that much.
  const furthest = Math.floor(width / 2 / COLUMN - 0.5);
  const room = 2 * furthest + 1;
  if (room < 3) return undefined;
  const count = Math.min(3 + Math.floor(random() * 7), room);
  return {
    count,
    row: 1 + Math.floor(random() * (height / ROW - 1)),
    column: Math.floor(random() * (room - count + 1)) - furthest,
  };
}

/** In how many seconds a cell loses about two thirds of its heat. */
const COOLING = 0.36;

/** The cells that are hot, each with a heat from 0 to 1. */
export class Heat {
  private readonly cells = new Map<string, Cell & { heat: number }>();

  /** Heats a cell. If it is hotter already, it stays as it is. */
  warm({ column, row }: Cell, heat: number) {
    const key = `${column} ${row}`;
    if ((this.cells.get(key)?.heat ?? 0) < heat) this.cells.set(key, { column, row, heat });
  }

  /** Lets time pass. A cell that is cold is forgotten. */
  cool(seconds: number) {
    for (const [key, cell] of this.cells) {
      cell.heat *= Math.exp(-seconds / COOLING);
      if (cell.heat < 0.015) this.cells.delete(key);
    }
  }

  /** All hot cells. */
  list() {
    return [...this.cells.values()];
  }
}
