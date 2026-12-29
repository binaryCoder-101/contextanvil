import { motion } from "motion/react";
import { memo } from "react";
import { To } from "@/components/to";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Item } from "@/lib/decisions";
import { formatTokens } from "@/lib/format";
import { SECTION_INFO } from "@/lib/sections";

interface Props {
  item: Item;
  /** While the slider is dragged: change place at once. Flights would lag behind the slider. */
  calm: boolean;
  onOpen: (key: string) => void;
}

/**
 * One item. All lists give its card the same `layoutId`, so when it is decided differently,
 * Motion moves the card from its old place to the new one instead of just redrawing it.
 */
export const ItemCard = memo(function ItemCard({ item, calm, onOpen }: Props) {
  const { decision, title, column } = item;
  const { icon: Icon, color, label } = SECTION_INFO[decision.section];
  const { tokens_full: full, tokens_final: final } = decision;
  return (
    <motion.li
      layout={calm ? false : "position"}
      layoutId={calm ? undefined : item.key}
      initial={calm ? false : { opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.35, ease: "easeInOut" }}
      data-item={item.key}
      className="min-w-0"
    >
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            onClick={() => onOpen(item.key)}
            className="relative block h-10 w-full rounded-[0.6rem] border bg-card px-3 text-left text-xs transition-colors duration-300 outline-none hover:border-foreground/25 hover:bg-secondary/60 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <span className="flex items-center gap-2">
              <Icon className="size-3.5 shrink-0" style={{ color }} aria-hidden="true" />
              <span className="sr-only">{label}: </span>
              <span className="min-w-0 flex-1 truncate">{title}</span>
              <span className="font-mono text-[0.7rem] text-muted-foreground tabular-nums">
                {column === "compressed" && full > 0 && final > 0 && (
                  <>
                    {formatTokens(full)}
                    <To />
                  </>
                )}
                {formatTokens(column === "dropped" || final === 0 ? full : final)}
                <span className="sr-only"> tokens</span>
              </span>
            </span>
            {/* The score, as a fine line on the lower edge. */}
            <span className="absolute inset-x-3 -bottom-px h-0.5" aria-hidden="true">
              <span
                className="block h-full rounded-full opacity-65"
                style={{ width: `${decision.score * 100}%`, background: color }}
              />
            </span>
          </button>
        </TooltipTrigger>
        <TooltipContent side="bottom" sideOffset={4}>
          {decision.reason}
        </TooltipContent>
      </Tooltip>
    </motion.li>
  );
}, sameCard);

/** The reports share their decisions, so an item that is decided as before is the same object. */
function sameCard(a: Props, b: Props) {
  return (
    a.item.key === b.item.key &&
    a.item.decision === b.item.decision &&
    a.calm === b.calm &&
    a.onOpen === b.onOpen
  );
}
