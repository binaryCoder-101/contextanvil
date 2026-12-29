import { describe, expect, it } from "vitest";
import { fly } from "@/lib/burst";

const place = (frame: Keyframe) => {
  const [x, y] = [...String(frame.transform).matchAll(/(-?[\d.]+)px/g)].map((m) => Number(m[1]));
  return { x: x ?? NaN, y: y ?? NaN, opacity: Number(frame.opacity) };
};

describe("burst", () => {
  it("lets a spark start at the blow, fall in the end, and burn out", () => {
    const way = fly(100, 200, -Math.PI / 2, 400, 1.2).map(place);
    expect(way[0]).toMatchObject({ x: 100, y: 200, opacity: 1 });
    expect(Math.min(...way.map((at) => at.y))).toBeLessThan(150);
    expect(way.at(-1)?.y).toBeGreaterThan(way.at(-3)?.y ?? Infinity);
    expect(way.at(-1)?.opacity).toBe(0);
  });

  it("keeps a spark on the side it is thrown to", () => {
    const left = fly(100, 200, -Math.PI * 0.8, 300, 1).map(place);
    left.slice(1).forEach((at) => expect(at.x).toBeLessThan(100));
  });
});
