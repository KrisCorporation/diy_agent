"use client"

import * as React from "react"
import { Streamdown, useIsCodeFenceIncomplete } from "streamdown"
import type { Components } from "streamdown"

import {
  CodeBlock,
  CodeBlockActions,
  CodeBlockContent,
  CodeBlockCopyButton,
  CodeBlockHeader,
  CodeBlockLine,
  CodeBlockTitle,
} from "@/components/ui/code-block"
import { useHighlightedCode } from "@/hooks/use-highlighted-code"
import { cn } from "@/lib/utils"

// ---------------------------------------------------------------------------
// InlineCode — inline `code` (Streamdown routes here automatically when
// `inlineCode` is provided; fenced blocks go to `code` instead)
// ---------------------------------------------------------------------------

function InlineCode({
  className,
  children,
  ...props
}: React.ComponentProps<"code">) {
  return (
    <code
      className={cn(
        "relative rounded-md bg-muted px-1.5 py-0.5 font-mono text-[0.85em]",
        className
      )}
      {...props}
    >
      {children}
    </code>
  )
}

// ---------------------------------------------------------------------------
// BlockedImage — images are never loaded: a manipulated answer could leak data
// through the URL (![](https://site/?secret=...)) without any click.
// ---------------------------------------------------------------------------

function BlockedImage({ alt }: React.ComponentProps<"img">) {
  return (
    <span className="text-muted-foreground">
      [image non chargée{alt ? ` : ${alt}` : ""}]
    </span>
  )
}

// ---------------------------------------------------------------------------
// FencedCode — fenced code blocks routed to the shadcn CodeBlock.
// Streamdown passes `data-block` prop on fenced code only.
// ---------------------------------------------------------------------------

function FencedCode({
  className,
  children,
}: React.ComponentProps<"code">) {
  const incomplete = useIsCodeFenceIncomplete()

  // Extract language from "language-xxx" class
  const language = /language-(\w+)/.exec(className || "")?.[1] ?? "text"
  const code = String(children ?? "").replace(/\n$/, "")

  const highlightedLines = useHighlightedCode(code, language)

  return (
    <CodeBlock className="my-3">
      <CodeBlockHeader>
        <CodeBlockTitle>{language}</CodeBlockTitle>
        <CodeBlockActions>
          {/* Disable copy while the fence is still streaming */}
          <CodeBlockCopyButton value={code} disabled={incomplete} />
        </CodeBlockActions>
      </CodeBlockHeader>
      <CodeBlockContent>
        {highlightedLines
          ? highlightedLines.map((line, i) => (
              <CodeBlockLine key={i}>{line}</CodeBlockLine>
            ))
          : code}
      </CodeBlockContent>
    </CodeBlock>
  )
}

// ---------------------------------------------------------------------------
// Markdown — Streamdown wrapper for AI-generated text.
// Pass isAnimating while the message streams for incomplete-markdown handling.
// ---------------------------------------------------------------------------

export const Markdown = React.memo(function Markdown({
  children,
  isAnimating = false,
  className,
}: {
  children: string
  isAnimating?: boolean
  className?: string
}) {
  return (
    <div className={cn("text-sm leading-relaxed", className)}>
      <Streamdown
        components={
          {
            code: FencedCode,
            inlineCode: InlineCode,
            img: BlockedImage,
          } as unknown as Components
        }
        isAnimating={isAnimating}
      >
        {children}
      </Streamdown>
    </div>
  )
})
