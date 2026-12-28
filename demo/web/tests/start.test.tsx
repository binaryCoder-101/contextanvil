import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { CodeSample } from "@/components/start/code-sample";
import { Evidence } from "@/components/start/evidence";
import { Examples } from "@/components/start/examples";
import { Forge } from "@/components/start/forge";
import { Press } from "@/components/start/press";
import hero from "@/lib/hero.json";
import { answersAt, ITEMS, RUNS, runAt, sizeIn } from "@/lib/press";

describe("the recorded runs", () => {
  it("never go over their budget, and the pieces add up to the prompt", () => {
    for (const run of RUNS) {
      const pieces = ITEMS.reduce((sum, _, i) => sum + sizeIn(run, i), 0);
      expect(run.after).toBeLessThanOrEqual(run.budget);
      expect(run.kept).toHaveLength(ITEMS.length);
      // The rest is what the message format itself costs.
      expect(run.after - pieces, `budget ${run.budget}`).toBeGreaterThanOrEqual(0);
      expect(run.after - pieces, `budget ${run.budget}`).toBeLessThan(20);
    }
  });

  it("finds the run of a budget, also outside of the range", () => {
    expect(runAt(2_000).budget).toBe(2_000);
    expect(runAt(2_049).budget).toBe(2_000);
    expect(runAt(0)).toBe(RUNS[0]);
    expect(runAt(99_999)).toBe(RUNS.at(-1));
  });

  it("knows the size of kept, shortened and dropped items", () => {
    const run = runAt(2_000);
    const tool = ITEMS.findIndex((i) => i.name === "issue_refund");
    expect([ITEMS[tool]?.tokens, sizeIn(run, tool)]).toEqual([138, 101]);
    expect(sizeIn(run, run.kept.indexOf("0"))).toBe(0);
  });

  it("has the finished prompt in order: every kept item once, the question last", () => {
    const kept = [...runAt(hero.budget).kept].flatMap((digit, i) => (digit === "1" ? [i] : []));
    expect(hero.order.toSorted((a, b) => a - b)).toEqual(kept);
    expect(ITEMS[hero.order.at(-1) ?? 0]?.section).toBe("query");
  });

  it("takes the stored answers with the closest ratio, like the API", () => {
    expect(answersAt(1_400).budget).toBe(1_000);
    expect(answersAt(1_500).budget).toBe(2_000);
    expect(answersAt(6_500).budget).toBe(4_000);
  });
});

describe("start page", () => {
  it("shows the benchmark numbers with their limits", () => {
    render(<Evidence />);
    const all = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(all).toContain("ContextAnvil1,888 tokens64% right");
    expect(all).toContain("Send everything8,046 tokens53% right");
    expect(screen.getByText(/failed outright for 100 of 400/)).toBeInTheDocument();
    expect(screen.getByText(/Top-k search does as well here: 63%/)).toBeInTheDocument();
  });

  it("shows the answers of the chosen example, wrong ones too", async () => {
    render(<Examples />);
    await userEvent.click(screen.getByRole("tab", { name: "Long chat" }));
    const rows = within(screen.getByRole("tabpanel")).getAllByRole("listitem");
    expect(rows).toHaveLength(4);
    expect(rows[0]).toHaveTextContent(/ContextAnvil.*Correct.*KTR-4482/);
    expect(rows[2]).toHaveTextContent(/Cut off.*Wrong/);
  });

  it("explains a step of the pipeline when it is chosen", async () => {
    render(<Forge />);
    expect(screen.getByText(/becomes an item of the same shape/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^allocate/ }));
    expect(screen.getByText(/56 items make it in, 78 stay out/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^allocate/ })).toHaveAttribute(
      "aria-current",
      "step",
    );
  });

  it("starts the press at the budget of the example", () => {
    render(<Press />);
    expect(screen.getByTestId("press-total")).toHaveTextContent("1,998of 6,866 tokens");
    expect(screen.getByRole("slider")).toHaveAttribute(
      "aria-valuetext",
      "2,000 tokens. 56 of 134 items stay.",
    );
  });

  it("prints the report as the library does", () => {
    render(<CodeSample />);
    const output = screen.getByRole("region", { name: "Output" }).textContent ?? "";
    expect(output).toContain("Tokens: 6,866 -> 1,998 (saved 4,868, 70.9%)");
    expect(output).toContain("Decisions: 54 kept, 2 compressed, 78 dropped");
  });
});
