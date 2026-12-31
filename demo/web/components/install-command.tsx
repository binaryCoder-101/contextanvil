import { INSTALL_COMMAND } from "@/lib/links";
import { cn } from "cn";
import { CopyButton } from "./copy-button";

/** The line that installs the library, with a button to copy it. */
export function InstallCommand({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "flex items-center gap-2 rounded-full border bg-background/80 text-left shadow-[inset_0_1px_0_var(--rim)]",
        className,
      )}
    >
      <span aria-hidden="true" className="font-mono text-sm text-brand select-none">
        $
      </span>
      <code
        className="flex-1 overflow-x-auto py-1 font-mono text-sm whitespace-nowrap [scrollbar-width:none]"
        tabIndex={0}
      >
        {INSTALL_COMMAND}
      </code>
      <CopyButton text={INSTALL_COMMAND} />
    </div>
  );
}
