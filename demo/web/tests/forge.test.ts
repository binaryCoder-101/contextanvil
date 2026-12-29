import { describe, expect, it, vi } from "vitest";
import { heatColor, isQuiet, metal, onQuiet, onStrike, setQuiet, strike } from "@/lib/forge";

describe("forge", () => {
  it("gives hotter metal a brighter color, and never leaves the scale", () => {
    const light = (heat: number) =>
      (heatColor(heat, true).match(/\d+/g) ?? []).reduce((sum, part) => sum + Number(part), 0);
    expect(light(0.2)).toBeLessThan(light(0.6));
    expect(light(0.6)).toBeLessThan(light(1));
    expect(heatColor(9, true)).toBe(heatColor(1, true));
    expect(heatColor(-1, false)).toBe(heatColor(0, false));
  });

  it("mixes a color with white and with black", () => {
    expect(metal("#4a90ff", 0)).toBe("rgb(74 144 255)");
    expect(metal("#4a90ff", 1)).toBe("rgb(255 255 255)");
    expect(metal("#4a90ff", -1)).toBe("rgb(0 0 0)");
  });

  it("tells everyone about a blow, until they stop listening", () => {
    const heard = vi.fn();
    const stop = onStrike(heard);
    strike({ x: 1, y: 2, power: 0.5 });
    stop();
    strike({ x: 3, y: 4, power: 1 });
    expect(heard.mock.calls).toEqual([[{ x: 1, y: 2, power: 0.5 }]]);
  });

  it("remembers whether the page is paused, also for the stylesheet", () => {
    const heard = vi.fn();
    const stop = onQuiet(heard);
    setQuiet(true);
    setQuiet(true);
    expect([isQuiet(), heard.mock.calls.length]).toEqual([true, 1]);
    expect(document.documentElement).toHaveAttribute("data-quiet");
    setQuiet(false);
    expect(document.documentElement).not.toHaveAttribute("data-quiet");
    stop();
  });
});
