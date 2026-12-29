import type { Report, SweepResponse } from "./api";

/** The report for each position of the budget slider, by budget. */
export type Reports = ReadonlyMap<number, Report>;

/** The API sends every different decision once; here each report gets its own list back. */
export function toReports({ decisions, builds }: SweepResponse): Reports {
  return new Map(
    builds.map(({ report, decisions: places }) => [
      report.budget_available,
      { ...report, decisions: places.flatMap((place) => decisions[place] ?? []) },
    ]),
  );
}
