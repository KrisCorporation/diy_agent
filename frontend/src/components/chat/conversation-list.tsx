import { MessageSquarePlus, Trash2 } from "lucide-react";
import type { Conversation } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";

export function ConversationList({
  conversations,
  activeId,
  onNew,
  onOpen,
  onDelete,
}: {
  conversations: Conversation[];
  activeId: number | null;
  onNew: () => void;
  onOpen: (conversation: Conversation) => void;
  onDelete: (id: number) => void;
}) {
  return (
    <div className="w-64 border-r bg-muted/20 flex flex-col min-h-0 overflow-hidden">
      <div className="p-3 border-b shrink-0">
        <Button onClick={onNew} className="w-full gap-2" size="sm">
          <MessageSquarePlus className="h-4 w-4" />
          New Chat
        </Button>
      </div>
      <ScrollArea className="flex-1 min-h-0">
        <div className="p-2 space-y-1">
          {conversations.map((conv) => (
            <div
              key={conv.id}
              className={cn(
                "group flex items-center justify-between p-2 rounded-md cursor-pointer hover:bg-muted text-sm",
                activeId === conv.id && "bg-muted"
              )}
              onClick={() => onOpen(conv)}
            >
              <span className="truncate flex-1">{conv.title}</span>
              <Button
                variant="ghost"
                size="icon"
                className="h-6 w-6 opacity-0 group-hover:opacity-100 shrink-0"
                onClick={(e) => {
                  e.stopPropagation();
                  onDelete(conv.id);
                }}
              >
                <Trash2 className="h-3 w-3" />
              </Button>
            </div>
          ))}
        </div>
      </ScrollArea>
    </div>
  );
}
