"use client"

import * as React from "react"
import {
  CheckCircle2Icon,
  Loader2Icon,
  WrenchIcon,
  XCircleIcon,
} from "lucide-react"

import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from "@/components/ui/trace"
import { CodeBlock, CodeBlockContent } from "@/components/ui/code-block"
import { cn } from "@/lib/utils"

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface ToolStep {
  id: string
  name: string
  args: Record<string, unknown>
  result?: string
  status: "running" | "done" | "error"
}

// ---------------------------------------------------------------------------
// ToolLine — a single tool call as a trace line
// ---------------------------------------------------------------------------

function ToolLine({ step }: { step: ToolStep }) {
  const Icon =
    step.status === "running"
      ? Loader2Icon
      : step.status === "error"
        ? XCircleIcon
        : CheckCircle2Icon

  const title =
    step.status === "running"
      ? `Running ${step.name}…`
      : step.status === "error"
        ? `Failed to run ${step.name}`
        : `Ran ${step.name}`

  const hasOutput = step.result !== undefined

  if (!hasOutput) {
    return (
      <TraceLine status={step.status === "running" ? "running" : step.status === "error" ? "error" : undefined}>
        <TraceIcon>
          <Icon className={cn(step.status === "running" && "animate-spin")} />
        </TraceIcon>
        <TraceTitle>{title}</TraceTitle>
      </TraceLine>
    )
  }

  return (
    <TraceCollapsible>
      <TraceCollapsibleTrigger>
        <TraceLine status={step.status === "error" ? "error" : undefined}>
          <TraceIcon>
            <Icon />
          </TraceIcon>
          <TraceTitle>{title}</TraceTitle>
        </TraceLine>
      </TraceCollapsibleTrigger>
      <TraceCollapsibleContent>
        {Object.keys(step.args).length > 0 && (
          <div className="mb-2">
            <p className="text-xs text-muted-foreground/70 mb-1">Input</p>
            <CodeBlock size="sm">
              <CodeBlockContent wrap className="max-h-40">
                {JSON.stringify(step.args, null, 2)}
              </CodeBlockContent>
            </CodeBlock>
          </div>
        )}
        <div>
          <p className="text-xs text-muted-foreground/70 mb-1">Output</p>
          <CodeBlock size="sm" variant={step.status === "error" ? "destructive" : "default"}>
            <CodeBlockContent wrap className="max-h-64">
              {step.result}
            </CodeBlockContent>
          </CodeBlock>
        </div>
      </TraceCollapsibleContent>
    </TraceCollapsible>
  )
}

// ---------------------------------------------------------------------------
// ChainOfThought — summary line expanding into tool steps
// ---------------------------------------------------------------------------

export function ChainOfThought({
  steps,
  streaming,
  className,
}: {
  steps: ToolStep[]
  streaming?: boolean
  className?: string
}) {
  const [open, setOpen] = React.useState<boolean>()

  const running = streaming && steps.some((s) => s.status === "running")
  const failed = steps.filter((s) => s.status === "error").length

  const summaryTitle = running
    ? "Working…"
    : failed > 0
      ? `${steps.length - failed}/${steps.length} tools succeeded`
      : steps.length === 1
        ? "Used 1 tool"
        : `Used ${steps.length} tools`

  if (steps.length === 0) return null

  return (
    <Trace className={className}>
      <TraceCollapsible open={open ?? running} onOpenChange={setOpen}>
        <TraceCollapsibleTrigger>
          <TraceLine
            status={running ? "running" : failed > 0 ? "error" : undefined}
          >
            <TraceIcon>
              {running ? (
                <Loader2Icon className="animate-spin" />
              ) : failed > 0 ? (
                <XCircleIcon />
              ) : (
                <WrenchIcon />
              )}
            </TraceIcon>
            <TraceTitle>{summaryTitle}</TraceTitle>
          </TraceLine>
        </TraceCollapsibleTrigger>
        <TraceCollapsibleContent>
          <Trace>
            {steps.map((step) => (
              <ToolLine key={step.id} step={step} />
            ))}
          </Trace>
        </TraceCollapsibleContent>
      </TraceCollapsible>
    </Trace>
  )
}

// ---------------------------------------------------------------------------
// ThinkingLine — simple "thinking" indicator while waiting
// ---------------------------------------------------------------------------

export function ThinkingLine({ label = "Thinking…" }: { label?: string }) {
  return (
    <Trace>
      <TraceLine status="running">
        <TraceIcon>
          <Loader2Icon className="animate-spin" />
        </TraceIcon>
        <TraceTitle>{label}</TraceTitle>
      </TraceLine>
    </Trace>
  )
}
