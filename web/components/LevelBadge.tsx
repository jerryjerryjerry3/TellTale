/**
 * Status badge for the three ratings. Color + icon shape + text, so the
 * meaning never depends on telling colors apart.
 */
import { LEVEL_TEXT } from "@/lib/format";
import type { Level } from "@/lib/types";

const STYLE: Record<Level, string> = {
  consistent: "bg-ok-bg text-ok",
  worth_a_look: "bg-warn-bg text-warn",
  strongly_unusual: "bg-bad-bg text-bad",
};

export function LevelIcon({ level, size = 10 }: { level: Level; size?: number }) {
  // circle = consistent, triangle = worth a look, diamond = strongly unusual
  if (level === "consistent") return <svg width={size} height={size} viewBox="0 0 10 10" aria-hidden><circle cx="5" cy="5" r="4" fill="currentColor" /></svg>;
  if (level === "worth_a_look") return <svg width={size} height={size} viewBox="0 0 10 10" aria-hidden><path d="M5 1 9.3 9H.7z" fill="currentColor" /></svg>;
  return <svg width={size} height={size} viewBox="0 0 10 10" aria-hidden><path d="M5 .5 9.5 5 5 9.5.5 5z" fill="currentColor" /></svg>;
}

export default function LevelBadge({ level, small = false }: { level: Level; small?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full font-medium ${STYLE[level]} ${small ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs"}`}>
      <LevelIcon level={level} size={small ? 8 : 10} />
      {LEVEL_TEXT[level]}
    </span>
  );
}
