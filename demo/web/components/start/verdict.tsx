import { CircleCheck, CircleX } from "lucide-react";

export function Verdict({ correct }: { correct: boolean }) {
  const Icon = correct ? CircleCheck : CircleX;
  return (
    <span
      className={`inline-flex h-6 items-center gap-1 rounded-full pr-2.5 pl-1.5 text-xs font-medium ${correct ? "bg-good/12 text-good" : "bg-critical/12 text-critical"}`}
    >
      <Icon className="size-3.5" aria-hidden="true" />
      {correct ? "Correct" : "Wrong"}
    </span>
  );
}
