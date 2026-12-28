import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import { dismissToast, getToasts } from "@/lib/toast";

afterEach(() => {
  cleanup();
  getToasts().forEach((t) => dismissToast(t.id));
});

// jsdom draws nothing, so it lacks these; the components only need them to exist.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
Element.prototype.scrollIntoView ??= () => {};
Element.prototype.hasPointerCapture ??= () => false;
