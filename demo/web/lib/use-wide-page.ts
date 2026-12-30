import { usePathname } from "next/navigation";

/** For `data-wide`: the playground is wider than the other pages, and header and footer go along. */
export const useWidePage = () => usePathname() === "/playground" || undefined;
