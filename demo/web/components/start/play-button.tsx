import { Pause, Play } from "lucide-react";

interface Props {
  playing: boolean;
  onChange: (playing: boolean) => void;
  /** What moves, for screen readers. */
  label: string;
}

export function PlayButton({ playing, onChange, label }: Props) {
  const Icon = playing ? Pause : Play;
  return (
    <button
      type="button"
      onClick={() => onChange(!playing)}
      aria-label={`${playing ? "Pause" : "Play"} ${label}`}
      className="grid size-8 place-items-center rounded-full border text-muted-foreground transition-colors outline-none hover:bg-foreground/6 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      <Icon className="size-3.5 fill-current" aria-hidden="true" />
    </button>
  );
}
