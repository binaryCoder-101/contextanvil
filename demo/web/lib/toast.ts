/** Short messages at the edge of the screen. Any code can call `showToast`. */
export interface Toast {
  id: number;
  message: string;
}

let toasts: readonly Toast[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function set(next: readonly Toast[]) {
  toasts = next;
  listeners.forEach((listener) => listener());
}

/** A message that is already on the screen is not shown twice. */
export function showToast(message: string) {
  if (toasts.some((t) => t.message === message)) return;
  set([...toasts, { id: nextId++, message }]);
}

export const dismissToast = (id: number) => set(toasts.filter((t) => t.id !== id));
export const getToasts = () => toasts;

export function subscribeToToasts(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
