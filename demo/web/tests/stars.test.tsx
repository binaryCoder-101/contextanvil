import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SiteHeader } from "@/components/site-header";
import { formatStars } from "@/lib/format";
import { getStars } from "@/lib/stars";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));
afterEach(() => vi.unstubAllGlobals());

const github = (answer: () => Promise<Response>) => vi.stubGlobal("fetch", vi.fn(answer));

describe("stars on GitHub", () => {
  it("reads the number from GitHub's answer", async () => {
    github(async () => Response.json({ stargazers_count: 3 }));
    expect(await getStars()).toBe(3);
  });

  it("does without a number if GitHub refuses, breaks, or says something else", async () => {
    github(async () => Response.json({ message: "rate limit exceeded" }, { status: 403 }));
    expect(await getStars()).toBeUndefined();
    github(async () => Promise.reject(new TypeError("no network")));
    expect(await getStars()).toBeUndefined();
    github(async () => Response.json({ stargazers_count: "many" }));
    expect(await getStars()).toBeUndefined();
    github(async () => new Response("<html>"));
    expect(await getStars()).toBeUndefined();
  });

  it("shortens large numbers", () => {
    expect([0, 3, 999, 1234, 15_600].map(formatStars)).toEqual(["0", "3", "999", "1.2K", "16K"]);
  });

  // The pretend browser leaves out the spaces between the parts of a name.
  it("shows the number in the header's button, and only the button without one", () => {
    const { rerender } = render(<SiteHeader stars={3} />);
    expect(screen.getByRole("link", { name: /^GitHub\s*3\s*stars$/ })).toBeVisible();
    rerender(<SiteHeader stars={1} />);
    expect(screen.getByRole("link", { name: /^GitHub\s*1\s*star$/ })).toBeVisible();
    rerender(<SiteHeader />);
    expect(screen.getByRole("link", { name: "GitHub" })).toBeVisible();
  });
});
