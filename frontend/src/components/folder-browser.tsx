"use client"

import * as React from "react"
import {
  FolderIcon,
  FolderOpenIcon,
  ArrowUpIcon,
  HomeIcon,
  Loader2Icon,
} from "lucide-react"

import { api } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { cn } from "@/lib/utils"

interface BrowseResult {
  path: string
  parent: string | null
  is_home: boolean
  directories: { name: string; path: string }[]
  truncated: boolean
}

/**
 * FolderBrowser — navigate the server's filesystem (home directory tree)
 * and pick a folder. Click a folder to enter it; use the header button
 * to select the current location.
 */
export function FolderBrowser({
  onSelect,
  className,
}: {
  /** Called with the browsed path when the user confirms the current folder. */
  onSelect: (path: string) => void
  className?: string
}) {
  const [current, setCurrent] = React.useState<BrowseResult | null>(null)
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState<string | null>(null)

  const browse = React.useCallback(async (path?: string) => {
    setLoading(true)
    setError(null)
    try {
      const result = await api.files.browse(path)
      setCurrent(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to browse")
    } finally {
      setLoading(false)
    }
  }, [])

  React.useEffect(() => {
    browse()
  }, [browse])

  return (
    <div className={cn("flex w-full min-w-0 flex-col gap-2", className)}>
      {/* Current location bar */}
      <div className="flex w-full min-w-0 items-center gap-1.5 rounded-md border bg-muted/40 px-2 py-1.5">
        {current?.parent && (
          <Button
            variant="ghost"
            size="icon"
            className="h-6 w-6 shrink-0"
            onClick={() => browse(current.parent!)}
            title="Dossier parent"
          >
            <ArrowUpIcon className="h-3.5 w-3.5" />
          </Button>
        )}
        {current?.is_home && (
          <HomeIcon className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        )}
        <span
          className="min-w-0 flex-1 truncate text-xs font-mono text-muted-foreground"
          title={current?.path}
        >
          {current?.path ?? "…"}
        </span>
        <Button
          variant="secondary"
          size="sm"
          className="h-6 shrink-0 text-xs"
          disabled={!current}
          onClick={() => current && onSelect(current.path)}
        >
          Sélectionner ce dossier
        </Button>
      </div>

      {/* Directory list */}
      <ScrollArea className="h-56 w-full min-w-0 rounded-md border">
        {loading ? (
          <div className="flex h-full items-center justify-center p-4">
            <Loader2Icon className="h-5 w-5 animate-spin text-muted-foreground" />
          </div>
        ) : error ? (
          <div className="p-4 text-sm text-destructive">{error}</div>
        ) : current?.directories.length === 0 ? (
          <div className="p-4 text-sm text-muted-foreground">
            Aucun sous-dossier
          </div>
        ) : (
          <div className="p-1">
            {current?.directories.map((dir) => (
              <button
                key={dir.path}
                onClick={() => browse(dir.path)}
                className="flex w-full min-w-0 items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm hover:bg-muted transition-colors"
                title={dir.path}
              >
                <FolderIcon className="h-4 w-4 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1 truncate">{dir.name}</span>
              </button>
            ))}
            {current?.truncated && (
              <p className="px-2 py-1 text-xs text-muted-foreground">
                Liste tronquée (max 200 dossiers)
              </p>
            )}
          </div>
        )}
      </ScrollArea>

      <p className="text-xs text-muted-foreground flex items-center gap-1">
        <FolderOpenIcon className="h-3 w-3" />
        Navigation limitée à votre dossier personnel. Saisissez un chemin
        manuellement pour aller ailleurs.
      </p>
    </div>
  )
}
