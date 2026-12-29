import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CodeSample } from "@/components/start/code-sample";
import { Evidence } from "@/components/start/evidence";
import { Examples } from "@/components/start/examples";
import { Flow } from "@/components/start/flow";
import { Forge } from "@/components/start/forge";
import { Limits } from "@/components/start/limits";
import { Press } from "@/components/start/press";
import hero from "@/lib/hero.json";
import { answersAt, ITEMS, LOG, partsOf, RUNS, runAt, sizeIn, toSticks } from "@/lib/press";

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

  it("gives a reason for every document and tool that agrees with the run", () => {
    const run = runAt(hero.budget);
    const places = ITEMS.flatMap(({ section }, i) =>
      section === "docs" || section === "tools" ? [i] : [],
    );
    expect(LOG.map(([index]) => index)).toEqual(places);
    for (const [index, decision, reason] of LOG) {
      expect(decision === "dropped", ITEMS[index]?.name).toBe(sizeIn(run, index) === 0);
      expect(reason).not.toBe("");
    }
  });

  it("become sticks that never pass the budget, with one for the smallest part", () => {
    for (const run of RUNS) {
      for (const width of [45, 100]) {
        const unit = 7_000 / width;
        const parts = partsOf(run, true);
        const sticks = toSticks(parts, Math.floor(run.after / unit));
        expect(sticks.length * unit).toBeLessThanOrEqual(run.budget);
        expect([...new Set(sticks)]).toEqual(parts.map((part) => part.section));
      }
    }
    expect(toSticks([], 0)).toEqual([]);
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
    expect(output).toMatch(
      /issue_refund +tools +minified +1\.00 +138->101 {2}minified to fit budget/,
    );
    expect(output).toMatch(/track_package +tools +dropped +0\.00 +64->0 {2}low relevance/);
  });

  it("tells in words what the diagram shows", () => {
    render(<Flow />);
    expect(
      screen.getByText(/Tools: 60, Question: 1\. All 134 items, 6,866 tokens/),
    ).toHaveTextContent("56 items with 1,998 tokens go on to your client and the model.");
  });

  it("starts to move when it is seen, also if two reports come at once", () => {
    let report: IntersectionObserverCallback = () => {};
    const Observer = globalThis.IntersectionObserver;
    vi.stubGlobal(
      "IntersectionObserver",
      class extends Observer {
        constructor(callback: IntersectionObserverCallback) {
          super(callback);
          report = callback;
        }
      },
    );
    render(<Flow />);
    expect(screen.getByRole("button", { name: "Play the moving pieces" })).toBeInTheDocument();
    const entries = [false, true].map((isIntersecting) => ({ isIntersecting }));
    act(() => report(entries as IntersectionObserverEntry[], {} as IntersectionObserver));
    expect(screen.getByRole("button", { name: "Pause the moving pieces" })).toBeInTheDocument();
  });

  it("says where the budget and the benchmarks have their limits", () => {
    render(<Limits />);
    expect(screen.getByText("1,080 questions at 5 budgets")).toBeInTheDocument();
    expect(screen.getByText(/the prompt can go over the budget/)).toBeInTheDocument();
    expect(screen.getByText(/At 1,000 tokens, our own answer .* is wrong/)).toBeInTheDocument();
  });
});
