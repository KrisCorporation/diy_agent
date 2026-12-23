"use client"

import * as React from "react"
import { BrainIcon, Loader2Icon } from "lucide-react"

import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from "@/components/ui/trace"
import { cn } from "@/lib/utils"

// ---------------------------------------------------------------------------
// Reasoning — collapsible display of the model's chain-of-thought
// ---------------------------------------------------------------------------

export function Reasoning({
  content,
  streaming,
  defaultOpen = false,
  className,
}: {
  content: string
  streaming?: boolean
  defaultOpen?: boolean
  className?: string
}) {
  const [open, setOpen] = React.useState<boolean>(defaultOpen)

  // Auto-open while streaming, let user control afterwards
  const isOpen = streaming ? true : open

  if (!content) return null

  return (
    <Trace className={className}>
      <TraceCollapsible open={isOpen} onOpenChange={setOpen}>
        <TraceCollapsibleTrigger>
          <TraceLine status={streaming ? "running" : undefined}>
            <TraceIcon>
              {streaming ? (
                <Loader2Icon className="animate-spin" />
              ) : (
                <BrainIcon />
              )}
            </TraceIcon>
            <TraceTitle>
              {streaming ? "Thinking…" : "Thought process"}
            </TraceTitle>
          </TraceLine>
        </TraceCollapsibleTrigger>
        <TraceCollapsibleContent>
          <p
            className={cn(
              "text-sm text-muted-foreground whitespace-pre-wrap leading-relaxed",
              streaming && "animate-pulse"
            )}
          >
            {content}
            {streaming && <span className="animate-pulse">▊</span>}
          </p>
        </TraceCollapsibleContent>
      </TraceCollapsible>
    </Trace>
  )
}
