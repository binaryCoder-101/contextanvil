import { describe, expect, it } from "vitest";
import { cellAt, cellNear, cellsAround, COLUMN, Heat, placeRun, ROW } from "@/lib/honeycomb";

describe("the places of the cells", () => {
  it("moves every second row by half a cell", () => {
    expect(cellAt(3, 2)).toEqual({ x: 3 * COLUMN, y: 2 * ROW });
    expect(cellAt(3, 3)).toEqual({ x: 3.5 * COLUMN, y: 3 * ROW });
    expect(cellAt(-1, 1).x).toBe(-0.5 * COLUMN);
  });

  it("keeps the same distance to all six neighbors, so that all gaps are alike", () => {
    const { x, y } = cellAt(0, 1);
    expect(Math.hypot(x, y)).toBeCloseTo(COLUMN, 0);
  });

  it("finds the cell under the pointer, also near its edges and left of the middle", () => {
    for (const cell of [
      { column: 4, row: 0 },
      { column: -7, row: 3 },
      { column: 12, row: 8 },
    ]) {
      const { x, y } = cellAt(cell.column, cell.row);
      for (const [right, down] of [
        [0, 0],
        [8, 0],
        [-8, 2],
        [0, 9],
        [2, -8],
      ] as const)
        expect(cellNear({ x: x + right, y: y + down })).toEqual(cell);
    }
  });
});

describe("a blow", () => {
  it("reaches the cells around it, the nearest first", () => {
    const cells = cellsAround(cellAt(30, 10), 25);
    expect(cells).toHaveLength(7); // the one that was hit, and the six around it
    expect(cells[0]).toEqual({ column: 30, row: 10, far: 0 });
    const far = cells.map((cell) => cell.far);
    expect(far).toEqual([...far].sort((a, b) => a - b));
  });

  it("leaves no hole in the middle, and nothing above the page", () => {
    // As wide as the headline. In each row that it reaches, all cells side by side get hot.
    const cells = cellsAround({ x: 0, y: 250, width: 560 }, 300);
    const rows = Map.groupBy(cells, ({ row }) => row);
    expect(Math.min(...rows.keys())).toBe(0);
    for (const row of rows.values()) {
      const columns = row.map(({ column }) => column).sort((a, b) => a - b);
      expect(columns).toEqual(columns.map((_, i) => (columns[0] ?? 0) + i));
    }
  });

  it("is measured from the ends of something wide, so both sides get hot alike", () => {
    const cells = cellsAround({ x: 0, y: 6 * ROW, width: 600 }, 400);
    const [left, right] = [-1, 1].map((side) =>
      cells.filter((cell) => cell.row === 6 && Math.sign(cell.column) === side),
    );
    expect(left?.length).toBeGreaterThan(5);
    expect(left).toHaveLength(right?.length ?? 0);
    const cell = cells.find(({ column, row }) => column === 20 && row === 6);
    expect(cell?.far).toBeCloseTo((20 * COLUMN - 300) / 400);
  });
});

describe("a row that lights up", () => {
  /** Numbers that look random, but are the same each time. */
  const numbers = () => {
    let seed = 7;
    return () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  };

  it("is 3 to 9 cells long, never outside the window, and anywhere inside it", () => {
    const random = numbers();
    for (const width of [390, 1024, 1920]) {
      const runs = Array.from({ length: 600 }, () => placeRun(width, 800, random) ?? []).flat();
      const places = runs.flatMap(({ column, row, count }) => {
        expect(count).toBeGreaterThanOrEqual(3);
        expect(count).toBeLessThanOrEqual(9);
        return Array.from({ length: count }, (_, i) => cellAt(column + i, row));
      });
      for (const { x, y } of places) {
        expect(Math.abs(x)).toBeLessThan(width / 2);
        expect(y).toBeGreaterThan(0);
        expect(y).toBeLessThan(800);
      }
      // Cut the width into ten strips. None of them stays dark, also not in the middle.
      const strips = new Set(places.map(({ x }) => Math.floor((x / width + 0.5) * 10)));
      expect(strips.size, `${width} pixels`).toBe(10);
    }
  });

  it("is shorter where there is little room, and not there where there is none", () => {
    const random = numbers();
    for (let i = 0; i < 200; i++) {
      const { column, row, count } = placeRun(130, 500, random) ?? { column: 0, row: 0, count: 0 };
      expect(count).toBeGreaterThanOrEqual(3);
      expect(cellAt(column, row).x).toBeGreaterThan(-65);
      expect(cellAt(column + count - 1, row).x).toBeLessThan(65);
    }
    expect(placeRun(50, 500, random)).toBeUndefined();
  });
});

describe("heat", () => {
  it("cools down by the time that has passed, not by the number of frames", () => {
    const [fast, slow] = [new Heat(), new Heat()];
    for (const heat of [fast, slow]) heat.warm({ column: 1, row: 2 }, 1);
    for (let i = 0; i < 30; i++) fast.cool(0.01);
    for (let i = 0; i < 3; i++) slow.cool(0.1);
    expect(fast.list()[0]?.heat).toBeCloseTo(slow.list()[0]?.heat ?? 0, 6);
  });

  it("never makes a hot cell colder, and forgets a cold one", () => {
    const heat = new Heat();
    heat.warm({ column: 1, row: 2 }, 0.9);
    heat.warm({ column: 1, row: 2 }, 0.3);
    expect(heat.list()).toEqual([{ column: 1, row: 2, heat: 0.9 }]);
    heat.cool(3);
    expect(heat.list()).toEqual([]);
  });
});
