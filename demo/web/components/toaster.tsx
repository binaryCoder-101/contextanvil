"use client";

import { X } from "lucide-react";
import { Toast } from "radix-ui";
import { useSyncExternalStore } from "react";
import { type Toast as Message, dismissToast, getToasts, subscribeToToasts } from "@/lib/toast";

const NONE: readonly Message[] = [];

/** Shows the messages of `showToast`. A screen reader reads them aloud. */
export function Toaster() {
  const toasts = useSyncExternalStore(subscribeToToasts, getToasts, () => NONE);
  return (
    <Toast.Provider duration={6000}>
      {toasts.map(({ id, message }) => (
        <Toast.Root
          key={id}
          onOpenChange={(open) => !open && dismissToast(id)}
          className="flex items-start gap-3 rounded-lg border bg-popover p-3 text-sm text-popover-foreground shadow-lg data-open:animate-in data-open:fade-in-0 data-open:slide-in-from-bottom-2"
        >
          <Toast.Description className="flex-1">{message}</Toast.Description>
          <Toast.Close aria-label="Close" className="rounded p-0.5 hover:bg-muted">
            <X className="size-4" />
          </Toast.Close>
        </Toast.Root>
      ))}
      <Toast.Viewport className="fixed right-4 bottom-4 z-100 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2 outline-none" />
    </Toast.Provider>
  );
}
