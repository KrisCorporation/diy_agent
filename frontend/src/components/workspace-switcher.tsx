"use client"

import * as React from "react"
import {
  CheckIcon,
  ChevronsUpDownIcon,
  FolderIcon,
  PlusIcon,
  FolderOpenIcon,
} from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Button } from "@/components/ui/button"
import { FolderBrowser } from "@/components/folder-browser"
import { useWorkspaces } from "@/lib/workspace-context"

/**
 * WorkspaceSwitcher — dropdown in the sidebar header to switch between
 * workspaces or create a new one. Pattern: shadcn sidebar header docs.
 */
export function WorkspaceSwitcher() {
  const { isMobile } = useSidebar()
  const {
    workspaces,
    activeWorkspace,
    activeWorkspaceId,
    setActiveWorkspaceId,
    createWorkspace,
  } = useWorkspaces()

  const [createOpen, setCreateOpen] = React.useState(false)
  const [newName, setNewName] = React.useState("")
  const [newPath, setNewPath] = React.useState("")
  const [creating, setCreating] = React.useState(false)

  const handleCreate = async () => {
    if (!newName.trim() || !newPath.trim()) return
    setCreating(true)
    try {
      await createWorkspace(newName.trim(), newPath.trim())
      setCreateOpen(false)
      setNewName("")
      setNewPath("")
    } catch (e) {
      console.error("Failed to create workspace:", e)
    } finally {
      setCreating(false)
    }
  }

  return (
    <>
      <SidebarMenu>
        <SidebarMenuItem>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <SidebarMenuButton
                size="lg"
                tooltip={activeWorkspace?.name ?? "Sélectionner un workspace"}
                className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
              >
                <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                  <FolderIcon className="size-4" />
                </div>
                <div className="grid flex-1 min-w-0 text-left text-sm leading-tight">
                  <span className="truncate font-semibold">
                    {activeWorkspace?.name ?? "Workspace"}
                  </span>
                  <span className="truncate text-xs text-muted-foreground">
                    {activeWorkspace?.path ?? "Aucun workspace"}
                  </span>
                </div>
                <ChevronsUpDownIcon className="ml-auto size-4 shrink-0" />
              </SidebarMenuButton>
            </DropdownMenuTrigger>
            <DropdownMenuContent
              className="w-(--radix-dropdown-menu-trigger-width) min-w-56"
              align="start"
              side={isMobile ? "bottom" : "right"}
              sideOffset={4}
            >
              <DropdownMenuLabel className="text-xs text-muted-foreground">
                Workspaces
              </DropdownMenuLabel>
              {workspaces.map((ws) => (
                <DropdownMenuItem
                  key={ws.id}
                  onClick={() => setActiveWorkspaceId(ws.id)}
                  className="gap-2"
                >
                  <FolderIcon className="size-4 shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="truncate font-medium">{ws.name}</div>
                    <div className="truncate text-xs text-muted-foreground">
                      {ws.path}
                    </div>
                  </div>
                  <span className="text-xs text-muted-foreground">
                    {ws.chat_count}
                  </span>
                  {ws.id === activeWorkspaceId && (
                    <CheckIcon className="size-4 shrink-0" />
                  )}
                </DropdownMenuItem>
              ))}
              {workspaces.length === 0 && (
                <div className="px-2 py-3 text-sm text-muted-foreground">
                  Aucun workspace. Créez-en un pour commencer.
                </div>
              )}
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={() => setCreateOpen(true)} className="gap-2">
                <PlusIcon className="size-4" />
                Nouveau workspace
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </SidebarMenuItem>
      </SidebarMenu>

      {/* Create workspace dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="w-[calc(100vw-2rem)] max-w-lg">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FolderOpenIcon className="h-5 w-5" />
              Nouveau workspace
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3 py-2">
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Nom</label>
              <Input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Mon projet"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Dossier</label>
              <Input
                value={newPath}
                onChange={(e) => setNewPath(e.target.value)}
                placeholder="/home/user/projects/mon-projet"
              />
            </div>
            <FolderBrowser onSelect={setNewPath} />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Annuler
            </Button>
            <Button
              onClick={handleCreate}
              disabled={!newName.trim() || !newPath.trim() || creating}
            >
              Créer
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  )
}
