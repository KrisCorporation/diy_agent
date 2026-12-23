"use client"

import * as React from "react"

import { highlightCode } from "@/lib/highlighter"

/**
 * Highlight code with Shiki, returning one React node per line.
 *
 * While streaming, only the new lines are tokenized on each pass —
 * lines that did not change keep the same nodes so React skips them.
 * Returns plain text lines until the first highlight pass finishes,
 * and for languages not in the list.
 */
export function useHighlightedCode(code: string, language: string) {
  const [lines, setLines] = React.useState<React.ReactNode[] | null>(null)

  React.useEffect(() => {
    let cancelled = false

    highlightCode(code, language).then((highlighted) => {
      if (cancelled) return
      setLines(highlighted ?? code.replace(/\n$/, "").split("\n"))
    })

    return () => {
      cancelled = true
    }
  }, [code, language])

  return lines
}
