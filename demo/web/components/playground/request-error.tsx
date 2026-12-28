import { TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

/** A failed request, right where its result would have been. */
export function RequestError({ error, onRetry }: { error: Error; onRetry: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg border p-3 text-sm">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-critical" aria-hidden="true" />
      <p className="min-w-0 flex-1 break-words">{error.message}</p>
      <Button variant="outline" size="sm" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}
