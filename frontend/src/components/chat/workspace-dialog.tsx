import { useState } from "react";
import { FolderOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FolderBrowser } from "@/components/folder-browser";

/** Mounted only while open, so that the input starts from the current path. */
export function WorkspaceDialog({
  initialPath,
  activeWorkspaceName,
  onSave,
  onClose,
}: {
  initialPath: string;
  activeWorkspaceName?: string;
  onSave: (path: string) => void;
  onClose: () => void;
}) {
  const [path, setPath] = useState(initialPath);

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="w-[calc(100vw-2rem)] max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FolderOpen className="h-5 w-5" />
            Dossier de cette conversation
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-3 py-2">
          <Input
            value={path}
            onChange={(e) => setPath(e.target.value)}
            placeholder="/home/user/projects/mon-projet"
          />
          <FolderBrowser
            onSelect={onSave}
          />
          <p className="text-xs text-muted-foreground">
            Override du dossier pour cette conversation uniquement. Laissez
            vide pour hériter du workspace actif
            {activeWorkspaceName && (
              <> (<code>{activeWorkspaceName}</code>)</>
            )}
            . Gérez les workspaces dans la sidebar.
          </p>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            Annuler
          </Button>
          <Button onClick={() => onSave(path)}>
            Sauver le chemin saisi
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
