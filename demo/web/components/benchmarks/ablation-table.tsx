import { ArrowDown } from "lucide-react";
import { type AblationTable as Table, SUITE_INFO, VARIANTS } from "@/lib/benchmarks";
import { formatPercent, formatTokens } from "@/lib/format";

/** ContextAnvil with one thing changed at a time. Clear losses are set apart from noise. */
export function AblationTable({ table }: { table: Table }) {
  const { suites, budgets, accuracy } = table;
  const columns = suites.flatMap((suite) => budgets.map((budget) => ({ suite, budget })));
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-labelledby="ablations">
      <table className="w-full min-w-4xl text-left text-sm tabular-nums">
        <caption className="sr-only">Accuracy of each variant per suite and budget</caption>
        <thead>
          <tr>
            <th rowSpan={2} scope="col" className="py-2 pr-6 align-bottom font-medium">
              Variant
            </th>
            {suites.map((suite) => (
              <th
                key={suite}
                colSpan={budgets.length}
                scope="colgroup"
                className="px-3 pt-2 font-medium"
              >
                {SUITE_INFO[suite]?.label}
              </th>
            ))}
          </tr>
          <tr className="border-b text-muted-foreground">
            {columns.map(({ suite, budget }) => (
              <th key={suite + budget} scope="col" className="px-3 py-2 font-normal">
                {formatTokens(budget)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {VARIANTS.map(({ id, label, change }) => (
            <tr key={id} className="border-b">
              <th scope="row" className="max-w-72 py-2 pr-6 font-medium">
                {label}
                <span className="block text-xs font-normal text-muted-foreground">{change}</span>
              </th>
              {columns.map(({ suite, budget }) => {
                const value = accuracy(id, suite, budget);
                const lost = accuracy("contextanvil", suite, budget) - value;
                return (
                  <td key={suite + budget} className="px-3 py-2">
                    {lost >= 0.1 ? (
                      <strong className="font-semibold text-critical">
                        <ArrowDown
                          className="mr-0.5 inline size-3.5 align-[-0.15em]"
                          aria-label="Clearly worse:"
                        />
                        {formatPercent(value)}
                      </strong>
                    ) : (
                      formatPercent(value)
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
