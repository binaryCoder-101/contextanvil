import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import BenchmarksPage from "@/app/benchmarks/page";
import { ablationTable, parseResults, SUITES, suiteChart, VARIANTS } from "@/lib/benchmarks";
import ablations from "@/public/data/ablations.json";
import main from "@/public/data/latest.json";

it("has every number the page shows", () => {
  for (const suite of SUITES) {
    const { points } = suiteChart(parseResults(main), suite);
    expect(points.map((p) => p.budget)).toEqual([2000, 4000, 8000, 16_000, 32_000]);
  }
  const table = ablationTable(parseResults(ablations));
  for (const { id } of VARIANTS) {
    for (const suite of table.suites) {
      for (const budget of table.budgets) table.accuracy(id, suite, budget);
    }
  }
});

it("shows the same accuracy as the results file", () => {
  render(<BenchmarksPage />);
  const row = main.summary.find(
    (r) => r.suite === "doc_qa" && r.strategy === "topk" && r.budget === 2000,
  );
  const table = screen.getByRole("table", { name: /^Document questions/, hidden: true });
  const line = within(table).getByRole("row", { name: /^2,000/, hidden: true });
  expect(line).toHaveTextContent(`${Math.round((row?.accuracy ?? 0) * 100)}%`);
});

it("refuses results of the pretend model and gaps", () => {
  expect(() => parseResults({ ...main, fake_llm: true })).toThrow();
  const gap = { ...main, summary: main.summary.filter((r) => r.strategy !== "topk") };
  expect(() => suiteChart(parseResults(gap), "doc_qa")).toThrow("No result for doc_qa, topk");
});
