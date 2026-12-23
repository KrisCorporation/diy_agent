import { useMemo } from "react";
import { ShieldAlert, Wrench } from "lucide-react";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Tool } from "@/lib/api";

/**
 * ToolsField — pick which tools an agent may use.
 *
 * value semantics: null = every tool, [] = no tool, ["a","b"] = those tools.
 * Tools present in `value` but missing from `availableTools` (e.g. an MCP
 * server currently disabled) are shown as unavailable and kept, not erased.
 */
export function ToolsField({
  value,
  onChange,
  availableTools,
}: {
  value: string[] | null;
  onChange: (value: string[] | null) => void;
  availableTools: Tool[];
}) {
  const mode: "all" | "custom" = value === null ? "all" : "custom";
  const selected = useMemo(() => new Set(value ?? []), [value]);

  const bySource = useMemo(() => {
    const groups: Record<string, Tool[]> = { local: [], mcp: [] };
    for (const t of availableTools) {
      (groups[t.source] ??= []).push(t);
    }
    return groups;
  }, [availableTools]);

  // Selected tools that are not currently available (disabled MCP server…)
  const unavailable = useMemo(
    () =>
      (value ?? []).filter((name) => !availableTools.some((t) => t.name === name)),
    [value, availableTools]
  );

  const toggle = (name: string) => {
    const current = value ?? [];
    onChange(
      current.includes(name)
        ? current.filter((t) => t !== name)
        : [...current, name]
    );
  };

  const renderGroup = (source: string, label: string) => {
    const tools = bySource[source] ?? [];
    if (tools.length === 0) return null;
    return (
      <div key={source} className="space-y-1.5">
        <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
          {label}
        </p>
        <div className="grid gap-1 sm:grid-cols-2">
          {tools.map((tool) => {
            const checked = selected.has(tool.name);
            const disabled = mode === "all";
            return (
              <label
                key={tool.name}
                className={cn(
                  "flex items-center gap-2 rounded-md border px-2 py-1.5 text-sm cursor-pointer transition-colors",
                  checked && !disabled && "border-primary/40 bg-primary/5",
                  disabled && "opacity-60 cursor-default"
                )}
                title={tool.description}
              >
                <Checkbox
                  checked={mode === "all" ? true : checked}
                  disabled={disabled}
                  onCheckedChange={() => toggle(tool.name)}
                />
                <span className="flex-1 min-w-0 truncate font-mono text-xs">
                  {tool.name}
                </span>
                {tool.requires_approval && (
                  <ShieldAlert
                    className="h-3.5 w-3.5 shrink-0 text-amber-500"
                    aria-label="Soumis à approbation"
                  />
                )}
              </label>
            );
          })}
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Wrench className="h-4 w-4" />
        <span className="text-sm font-medium">Outils</span>
      </div>

      {/* Mode selector */}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => onChange(null)}
          className={cn(
            "flex-1 rounded-md border px-3 py-1.5 text-sm transition-colors",
            mode === "all"
              ? "border-primary bg-primary/10 font-medium"
              : "hover:bg-muted"
          )}
        >
          Tous les outils
        </button>
        <button
          type="button"
          onClick={() => onChange(value ?? [])}
          className={cn(
            "flex-1 rounded-md border px-3 py-1.5 text-sm transition-colors",
            mode === "custom"
              ? "border-primary bg-primary/10 font-medium"
              : "hover:bg-muted"
          )}
        >
          Sélection
          {mode === "custom" && (
            <Badge variant="secondary" className="ml-2">
              {selected.size}
            </Badge>
          )}
        </button>
      </div>

      {mode === "custom" && (
        <div className="space-y-3 rounded-md border p-3">
          {renderGroup("local", "Locaux")}
          {renderGroup("mcp", "MCP")}
          {selected.size === 0 && (
            <p className="text-xs text-amber-600 dark:text-amber-400">
              Aucun outil sélectionné : l'agent ne pourra utiliser aucun outil.
            </p>
          )}
        </div>
      )}

      {unavailable.length > 0 && (
        <div className="rounded-md border border-amber-500/40 bg-amber-500/5 p-2.5">
          <p className="text-xs font-medium text-amber-600 dark:text-amber-400">
            Outils indisponibles (serveur désactivé) — conservés :
          </p>
          <div className="mt-1 flex flex-wrap gap-1">
            {unavailable.map((name) => (
              <Badge key={name} variant="outline" className="font-mono text-xs">
                {name}
              </Badge>
            ))}
          </div>
        </div>
      )}

      <p className="text-xs text-muted-foreground flex items-center gap-1">
        <ShieldAlert className="h-3 w-3 text-amber-500" />
        = outil soumis à approbation avant exécution.
      </p>
    </div>
  );
}
