"use client"

import * as React from "react"
import {
  BrainIcon,
  CheckCircle2Icon,
  BookOpenIcon,
  Loader2Icon,
  ShieldAlertIcon,
  TerminalIcon,
  UsersIcon,
  WrenchIcon,
  XCircleIcon,
} from "lucide-react"

import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceDescription,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from "@/components/ui/trace"
import { CodeBlock, CodeBlockContent, CodeBlockLine } from "@/components/ui/code-block"
import { Button } from "@/components/ui/button"
import { useHighlightedCode } from "@/hooks/use-highlighted-code"
import type { Part } from "@/lib/api"
import { cn } from "@/lib/utils"

// ---------------------------------------------------------------------------
// DiffView — a unified diff, syntax-highlighted (Shiki "diff" grammar)
// ---------------------------------------------------------------------------

function DiffView({ diff }: { diff: string }) {
  const lines = useHighlightedCode(diff, "diff")
  return (
    <CodeBlock size="sm" className="mt-2">
      <CodeBlockContent wrap className="max-h-64">
        {lines
          ? lines.map((line, i) => <CodeBlockLine key={i}>{line}</CodeBlockLine>)
          : diff}
      </CodeBlockContent>
    </CodeBlock>
  )
}

// ---------------------------------------------------------------------------
// ToolPart — a single tool call in the trace
// ---------------------------------------------------------------------------

function ToolPart({
  part,
  onApprove,
  onDeny,
}: {
  part: Extract<Part, { type: "tool" }>
  onApprove?: (approvalId: string) => void
  onDeny?: (approvalId: string) => void
}) {
  const isBash = part.name === "bash"
  const ToolIcon = isBash ? TerminalIcon : WrenchIcon

  const statusIcon =
    part.status === "running" || part.status === "awaiting_approval" ? (
      <Loader2Icon className="animate-spin" />
    ) : part.status === "denied" ? (
      <XCircleIcon />
    ) : (
      <CheckCircle2Icon />
    )

  const title =
    part.status === "running"
      ? `Running ${part.name}…`
      : part.status === "awaiting_approval"
        ? `${part.name} wants to run`
        : part.status === "denied"
          ? `Denied ${part.name}`
          : `Ran ${part.name}`

  const command =
    isBash && typeof part.args.command === "string" ? part.args.command : null

  // Awaiting approval → show Confirmation UI inline
  if (part.status === "awaiting_approval" && part.approval_id) {
    return (
      <div className="my-1 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3">
        <div className="flex items-center gap-2 text-sm font-medium text-amber-600 dark:text-amber-400">
          <ShieldAlertIcon className="h-4 w-4" />
          Authorization required
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          The agent wants to run <strong>{part.name}</strong>
        </p>
        {command && (
          <CodeBlock size="sm" className="mt-2">
            <CodeBlockContent wrap>{command}</CodeBlockContent>
          </CodeBlock>
        )}
        {!command && Object.keys(part.args).length > 0 && !part.diff && (
          <CodeBlock size="sm" className="mt-2">
            <CodeBlockContent wrap>
              {JSON.stringify(part.args, null, 2)}
            </CodeBlockContent>
          </CodeBlock>
        )}
        {part.diff && (
          <div className="mt-2">
            <p className="text-xs text-muted-foreground mb-1">Changements proposés</p>
            <DiffView diff={part.diff} />
          </div>
        )}
        <div className="mt-3 flex gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => onDeny?.(part.approval_id!)}
          >
            Deny
          </Button>
          <Button
            size="sm"
            onClick={() => onApprove?.(part.approval_id!)}
            className="bg-amber-600 hover:bg-amber-700 text-white"
          >
            Approve
          </Button>
        </div>
      </div>
    )
  }

  const hasOutput = part.result !== undefined

  if (!hasOutput) {
    return (
      <TraceLine
        status={
          part.status === "running"
            ? "running"
            : part.status === "denied"
              ? "error"
              : undefined
        }
      >
        <TraceIcon>
          <ToolIcon />
        </TraceIcon>
        <TraceTitle>
          {title}
          {command && <span className="text-muted-foreground/70"> {command}</span>}
        </TraceTitle>
        <TraceIcon>{statusIcon}</TraceIcon>
      </TraceLine>
    )
  }

  return (
    <TraceCollapsible>
      <TraceCollapsibleTrigger>
        <TraceLine status={part.status === "denied" ? "error" : undefined}>
          <TraceIcon>
            <ToolIcon />
          </TraceIcon>
          <TraceTitle>
            {title}
            {command && <span className="text-muted-foreground/70"> {command}</span>}
          </TraceTitle>
          <TraceIcon>{statusIcon}</TraceIcon>
        </TraceLine>
      </TraceCollapsibleTrigger>
      <TraceCollapsibleContent>
        {Object.keys(part.args).length > 0 && (
          <div className="mb-2">
            <p className="mb-1 text-xs text-muted-foreground/70">Input</p>
            <CodeBlock size="sm">
              <CodeBlockContent wrap className="max-h-40">
                {JSON.stringify(part.args, null, 2)}
              </CodeBlockContent>
            </CodeBlock>
          </div>
        )}
        <div>
          <p className="mb-1 text-xs text-muted-foreground/70">Output</p>
          <CodeBlock
            size="sm"
            variant={part.status === "denied" ? "destructive" : "default"}
          >
            <CodeBlockContent wrap className="max-h-64">
              {part.result}
            </CodeBlockContent>
          </CodeBlock>
        </div>
      </TraceCollapsibleContent>
    </TraceCollapsible>
  )
}

// ---------------------------------------------------------------------------
// ReasoningPart — collapsible reasoning block
// - Force-open while streaming, auto-closes when the stream finishes
// - Long thoughts: limited height with scroll + "expand" toggle for full view
// ---------------------------------------------------------------------------

const REASONING_PREVIEW_LENGTH = 600

function ReasoningPart({
  content,
  streaming,
}: {
  content: string
  streaming?: boolean
}) {
  const [open, setOpen] = React.useState(false)
  const [expanded, setExpanded] = React.useState(false)
  const wasStreaming = React.useRef(false)
  const scrollRef = React.useRef<HTMLDivElement>(null)

  // Auto-close when streaming transitions to finished
  React.useEffect(() => {
    if (wasStreaming.current && !streaming) {
      setOpen(false)
    }
    wasStreaming.current = streaming ?? false
  }, [streaming])

  // Keep scrolled to bottom while streaming
  React.useEffect(() => {
    if (streaming && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [content, streaming])

  const isOpen = streaming ? true : open
  const isLong = content.length > REASONING_PREVIEW_LENGTH

  return (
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
          <TraceTitle>{streaming ? "Thinking…" : "Thought"}</TraceTitle>
        </TraceLine>
      </TraceCollapsibleTrigger>
      <TraceCollapsibleContent>
        <div className="space-y-2">
          <div
            ref={scrollRef}
            className={cn(
              "whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground overflow-y-auto pr-2",
              expanded ? "max-h-none" : "max-h-64",
              streaming && "animate-pulse"
            )}
          >
            {content}
            {streaming && <span className="animate-pulse">▊</span>}
          </div>
          {isLong && !streaming && (
            <button
              onClick={() => setExpanded(!expanded)}
              className="text-xs text-muted-foreground/70 hover:text-foreground underline underline-offset-2 transition-colors"
            >
              {expanded ? "Reduce" : "Show full thought"}
            </button>
          )}
        </div>
      </TraceCollapsibleContent>
    </TraceCollapsible>
  )
}

// ---------------------------------------------------------------------------
// SourcesPart — documents retrieved from the knowledge base (RAG)
// ---------------------------------------------------------------------------

function SourcesPart({
  documents,
}: {
  documents: Extract<Part, { type: "sources" }>["documents"]
}) {
  const [open, setOpen] = React.useState(false)

  if (documents.length === 0) return null

  return (
    <TraceCollapsible open={open} onOpenChange={setOpen}>
      <TraceCollapsibleTrigger>
        <TraceLine>
          <TraceIcon>
            <BookOpenIcon />
          </TraceIcon>
          <TraceTitle>
            {documents.length === 1
              ? "Consulted 1 source"
              : `Consulted ${documents.length} sources`}
          </TraceTitle>
        </TraceLine>
      </TraceCollapsibleTrigger>
      <TraceCollapsibleContent>
        <div className="space-y-2">
          {documents.map((doc, i) => (
            <div key={i} className="rounded-md border bg-muted/30 p-2.5">
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-medium text-muted-foreground">
                  Source {i + 1}
                </span>
                <span className="text-xs text-muted-foreground/70">
                  score {doc.score}
                </span>
              </div>
              <p className="text-xs text-muted-foreground line-clamp-3">
                {doc.content}
              </p>
              {doc.metadata && Object.keys(doc.metadata).length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {Object.entries(doc.metadata).map(([key, value]) => (
                    <span
                      key={key}
                      className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground"
                    >
                      {key}: {String(value)}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </TraceCollapsibleContent>
    </TraceCollapsible>
  )
}

// ---------------------------------------------------------------------------
// PartsTrace — renders ordered parts as a chronological trace
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// SubagentPart — a delegated sub-agent run (shadcn Subagent pattern).
// A collapsible line; open it for the task, the nested tool calls and result.
// ---------------------------------------------------------------------------

function SubagentPart({
  part,
  streaming,
  onApprove,
  onDeny,
}: {
  part: Extract<Part, { type: "subagent" }>
  streaming?: boolean
  onApprove?: (approvalId: string) => void
  onDeny?: (approvalId: string) => void
}) {
  const running = part.status === "running"
  const isLive = running && streaming

  return (
    <TraceCollapsible defaultOpen={running}>
      <TraceCollapsibleTrigger>
        <TraceLine status={isLive ? "running" : undefined}>
          <TraceIcon>
            {running ? (
              <Loader2Icon className="animate-spin" />
            ) : (
              <UsersIcon />
            )}
          </TraceIcon>
          <TraceTitle>
            {running
              ? `Running ${part.agent_name || "sub-agent"}…`
              : `Ran ${part.agent_name || "sub-agent"}`}
          </TraceTitle>
          {part.duration_ms != null && (
            <TraceDescription>
              {(part.duration_ms / 1000).toFixed(1)}s
            </TraceDescription>
          )}
        </TraceLine>
      </TraceCollapsibleTrigger>
      <TraceCollapsibleContent className="flex flex-col gap-2">
        {part.task && (
          <p className="text-xs text-muted-foreground italic border-l-2 pl-2">
            « {part.task} »
          </p>
        )}
        {/* Nested trace of the sub-agent's own reasoning / tool calls */}
        {part.parts.length > 0 && (
          <PartsTrace
            parts={part.parts}
            streaming={isLive}
            onApprove={onApprove}
            onDeny={onDeny}
          />
        )}
        {part.result && !running && (
          <p className="text-sm whitespace-pre-wrap">{part.result}</p>
        )}
      </TraceCollapsibleContent>
    </TraceCollapsible>
  )
}

export function PartsTrace({
  parts,
  streaming,
  onApprove,
  onDeny,
  className,
}: {
  parts: Part[]
  streaming?: boolean
  onApprove?: (approvalId: string) => void
  onDeny?: (approvalId: string) => void
  className?: string
}) {
  const items: React.ReactNode[] = []

  parts.forEach((part, i) => {
    // A part is "live" only if it's the last part overall AND we're streaming.
    // Once the model moves on (tool call or text), the previous part closes.
    const isLive = streaming && i === parts.length - 1

    if (part.type === "reasoning") {
      if (!part.content) return
      items.push(
        <ReasoningPart
          key={i}
          content={part.content}
          streaming={isLive}
        />
      )
    } else if (part.type === "sources") {
      items.push(<SourcesPart key={i} documents={part.documents} />)
    } else if (part.type === "tool") {
      items.push(
        <ToolPart
          key={part.id || i}
          part={part}
          onApprove={onApprove}
          onDeny={onDeny}
        />
      )
    } else if (part.type === "subagent") {
      items.push(
        <SubagentPart
          key={part.id || i}
          part={part}
          streaming={streaming}
          onApprove={onApprove}
          onDeny={onDeny}
        />
      )
    }
    // text parts are rendered separately as the message bubble,
    // but they count for position: a reasoning part before a text part
    // is no longer live and auto-closes.
  })

  if (items.length === 0) return null

  return <Trace className={className}>{items}</Trace>
}

// ---------------------------------------------------------------------------
// Helper: extract text content from parts
// ---------------------------------------------------------------------------

export function partsText(parts: Part[]): string {
  return parts
    .filter((p): p is Extract<Part, { type: "text" }> => p.type === "text")
    .map((p) => p.content)
    .join("")
}
