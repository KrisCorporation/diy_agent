import { cn } from "@/lib/utils";
import type { UsageInfo } from "@/lib/api";

/**
 * ContextIndicator — thin fill bar showing how full the model's context
 * window is, plus a note when older turns were dropped to fit the budget.
 */
export function ContextIndicator({ usage }: { usage: UsageInfo | null }) {
  if (!usage || !usage.context_window) return null;

  const used =
    usage.phase === "after" && usage.input_tokens != null
      ? usage.input_tokens
      : usage.estimated_input_tokens ?? 0;
  const window = usage.context_window;
  const ratio = Math.min(used / window, 1);
  const percent = Math.round(ratio * 100);
  const dropped = usage.dropped_turns ?? 0;

  const tone =
    ratio >= 0.9
      ? "bg-destructive"
      : ratio >= 0.7
        ? "bg-amber-500"
        : "bg-emerald-500";

  return (
    <div className="mt-2 flex items-center gap-2 text-[11px] text-muted-foreground">
      <div className="h-1 w-24 overflow-hidden rounded-full bg-muted">
        <div
          className={cn("h-full rounded-full transition-all", tone)}
          style={{ width: `${percent}%` }}
        />
      </div>
      <span className="tabular-nums">
        Contexte {percent}% · {formatTokens(used)}/{formatTokens(window)}
      </span>
      {dropped > 0 && (
        <span className="text-amber-600 dark:text-amber-400">
          · {dropped} tour{dropped > 1 ? "s" : ""} ancien{dropped > 1 ? "s" : ""} écarté{dropped > 1 ? "s" : ""}
        </span>
      )}
      {(usage.shortened_tools ?? 0) > 0 && (
        <span className="text-muted-foreground/70">
          · {usage.shortened_tools} résultat{usage.shortened_tools! > 1 ? "s" : ""} d'outil raccourci{usage.shortened_tools! > 1 ? "s" : ""}
        </span>
      )}
    </div>
  );
}

function formatTokens(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}
