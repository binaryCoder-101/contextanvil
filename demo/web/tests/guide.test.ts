import { describe, expect, it } from "vitest";
import { follow } from "@/lib/guide";

describe("the spark that follows the page", () => {
  it("comes as far with many short steps as with a few long ones", () => {
    let [fast, slow] = [0, 0];
    for (let i = 0; i < 12; i++) fast = follow(fast, 500, 1 / 60);
    for (let i = 0; i < 4; i++) slow = follow(slow, 500, 1 / 20);
    expect(fast).toBeCloseTo(slow, 6);
    expect(fast).toBeGreaterThan(300);
    expect(fast).toBeLessThan(500);
  });

  it("really arrives, up and down, and stays there without running past", () => {
    for (const [from, to] of [
      [0, 900],
      [900, 100],
    ] as const) {
      let place: number = from;
      for (let i = 0; i < 120; i++) {
        place = follow(place, to, 1 / 60);
        expect(Math.abs(place - to)).toBeLessThanOrEqual(Math.abs(from - to));
      }
      expect(place).toBe(to);
      expect(follow(place, to, 1 / 60)).toBe(to);
    }
  });
});
