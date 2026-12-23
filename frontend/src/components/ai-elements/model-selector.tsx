"use client"

import { ChevronDownIcon, CpuIcon } from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { InputGroupButton } from "@/components/ui/input-group"
import type { ProviderInfo } from "@/lib/api"
import { parseModelValue } from "@/lib/model"

// ---------------------------------------------------------------------------
// ModelSelector — dropdown to pick the model, grouped by provider.
// Pattern: https://ui.shadcn.com/docs/ai-elements/base/model-selector
// ---------------------------------------------------------------------------

export function ModelSelector({
  providers,
  value,
  onValueChange,
}: {
  providers: ProviderInfo[]
  /** Currently selected model as "provider:model" */
  value: string
  onValueChange: (value: string) => void
}) {
  const displayName = parseModelValue(value).model || "Model"

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <InputGroupButton size="sm" className="gap-1.5">
          <CpuIcon />
          <span className="max-w-32 truncate">{displayName}</span>
          <ChevronDownIcon />
        </InputGroupButton>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuRadioGroup value={value} onValueChange={onValueChange}>
          {providers.map((provider) => (
            <DropdownMenuGroup key={provider.name}>
              <DropdownMenuLabel className="flex items-center justify-between">
                {provider.display_name}
                {!provider.configured && (
                  <span className="text-xs text-muted-foreground">N/A</span>
                )}
              </DropdownMenuLabel>
              {provider.models.length === 0 ? (
                <div className="px-2 py-1.5 text-xs text-muted-foreground">
                  No models available
                </div>
              ) : (
                provider.models.map((model) => {
                  const itemValue = `${provider.name}:${model.name}`
                  return (
                    <DropdownMenuRadioItem
                      key={itemValue}
                      value={itemValue}
                      disabled={!provider.configured}
                    >
                      <span className="flex-1 truncate">{model.name}</span>
                      {model.size && (
                        <span className="text-xs text-muted-foreground">
                          {(model.size / 1e9).toFixed(1)} GB
                        </span>
                      )}
                    </DropdownMenuRadioItem>
                  )
                })
              )}
            </DropdownMenuGroup>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
