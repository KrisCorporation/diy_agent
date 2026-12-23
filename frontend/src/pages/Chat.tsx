import { useCallback, useEffect, useState } from "react";
import { Bot, FolderOpen, Sparkles } from "lucide-react";
import { api, type Agent, type Conversation, type ModelsResponse } from "@/lib/api";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Composer } from "@/components/chat/composer";
import { ConversationList } from "@/components/chat/conversation-list";
import { MessageList } from "@/components/chat/message-list";
import { WorkspaceDialog } from "@/components/chat/workspace-dialog";
import { useChat } from "@/hooks/use-chat";
import { parseModelValue } from "@/lib/model";
import { useWorkspaces } from "@/lib/workspace-context";
import { cn } from "@/lib/utils";

/** Remounted on workspace change: the view resets and any stream is stopped. */
export function ChatPage() {
  const { activeWorkspaceId } = useWorkspaces();
  return <Chat key={activeWorkspaceId ?? "none"} />;
}

function Chat() {
  const { activeWorkspace, activeWorkspaceId } = useWorkspaces();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [modelsData, setModelsData] = useState<ModelsResponse | null>(null);
  const [input, setInput] = useState("");
  const [agentChoice, setAgentChoice] = useState(""); // manual pin (used when autoRoute is off)
  const [autoRoute, setAutoRoute] = useState(true); // router picks the best agent per message
  // "provider:model" picked by hand; "" = use the agent's
  const [modelChoice, setModelChoice] = useState("");
  const [thinking, setThinking] = useState(false);
  const [useRag, setUseRag] = useState(true);
  // Folder of the next conversation (existing ones store their own)
  const [newWorkspace, setNewWorkspace] = useState("");
  const [workspaceDialogOpen, setWorkspaceDialogOpen] = useState(false);

  // Also reloads the agents: the first message creates the default one
  const loadConversations = useCallback(() => {
    api.agents.list().then(setAgents).catch(console.error);
    api.chat
      .listConversations(activeWorkspaceId ?? undefined)
      .then(setConversations)
      .catch((error) => console.error("Failed to load conversations:", error));
  }, [activeWorkspaceId]);

  const chat = useChat(loadConversations);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    api.models.list().then(setModelsData).catch(console.error);
  }, []);

  const conversation = conversations.find((c) => c.id === chat.conversationId);
  // When autoRoute is on the router decides; otherwise the pinned/first agent answers
  const agentId = conversation
    ? String(conversation.agent_id)
    : agentChoice || String(agents[0]?.id ?? "");
  const agent = agents.find((a) => String(a.id) === agentId);

  const provider = agent?.provider || modelsData?.active_provider || "ollama";
  const agentModel =
    agent?.model ||
    modelsData?.providers.find((p) => p.name === provider)?.current_model ||
    "";
  const model = modelChoice || `${provider}:${agentModel}`;

  const workspace = chat.conversationId
    ? conversation?.workspace || ""
    : newWorkspace;
  const effectiveWorkspace =
    workspace || activeWorkspace?.path || agent?.workspace || "";

  const newChat = () => {
    chat.reset();
    setNewWorkspace("");
    setModelChoice("");
  };

  const openConversation = (target: Conversation) => {
    setModelChoice("");
    chat.open(target.id);
  };

  const deleteConversation = async (id: number) => {
    try {
      if (chat.conversationId === id) newChat();
      await api.chat.deleteConversation(id);
      loadConversations();
    } catch (error) {
      console.error("Failed to delete conversation:", error);
    }
  };

  const sendMessage = () => {
    if (!input.trim() || chat.isLoading) return;
    const override = modelChoice ? parseModelValue(modelChoice) : undefined;
    setInput("");
    chat.send({
      message: input,
      agent_id: autoRoute ? undefined : agentId ? Number(agentId) : undefined,
      auto_route: autoRoute,
      provider: override?.provider,
      model: override?.model,
      reasoning: thinking || undefined,
      use_rag: useRag,
      workspace: chat.conversationId ? undefined : newWorkspace || undefined,
      workspace_id: chat.conversationId ? undefined : activeWorkspaceId ?? undefined,
    });
  };

  const saveWorkspace = async (path: string) => {
    setWorkspaceDialogOpen(false);
    if (!chat.conversationId) {
      setNewWorkspace(path);
      return;
    }
    try {
      await api.chat.updateConversation(chat.conversationId, { workspace: path });
      loadConversations();
    } catch (error) {
      console.error("Failed to update workspace:", error);
    }
  };

  return (
    <div className="flex h-full">
      <ConversationList
        conversations={conversations}
        activeId={chat.conversationId}
        onNew={newChat}
        onOpen={openConversation}
        onDelete={deleteConversation}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <div className="p-3 border-b flex items-center justify-between gap-3 flex-wrap">
          <h2 className="text-sm font-medium text-muted-foreground truncate">
            {chat.conversationId ? conversation?.title || "Conversation" : "New Thread"}
          </h2>

          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              className="h-8 gap-1.5 text-xs max-w-40 min-w-0"
              onClick={() => setWorkspaceDialogOpen(true)}
              title={effectiveWorkspace || "Définir le workspace"}
            >
              <FolderOpen className="h-3.5 w-3.5 shrink-0" />
              <span className="min-w-0 truncate">
                {effectiveWorkspace ? effectiveWorkspace.split("/").pop() : "Workspace"}
              </span>
            </Button>

            {/* Auto-router toggle: when on, the router picks the best agent per message */}
            <Button
              variant={autoRoute ? "secondary" : "ghost"}
              size="sm"
              className={cn("h-8 gap-1.5 text-xs", autoRoute && "text-violet-600 dark:text-violet-400")}
              onClick={() => setAutoRoute(!autoRoute)}
              aria-pressed={autoRoute}
              title="Routeur automatique : choisit le meilleur agent à chaque message"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Auto</span>
            </Button>

            <Select
              value={agentId}
              onValueChange={(value) => {
                setAgentChoice(value);
                setModelChoice("");
                setAutoRoute(false); // picking an agent manually disables auto-routing
              }}
              disabled={autoRoute || chat.conversationId !== null}
            >
              <SelectTrigger className="w-32 h-8 text-xs">
                <Bot className="h-3.5 w-3.5 mr-1.5" />
                <SelectValue placeholder="Agent" />
              </SelectTrigger>
              <SelectContent>
                {agents.map((a) => (
                  <SelectItem key={a.id} value={String(a.id)}>
                    {a.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        {chat.routedAgent && (
          <div className="mx-auto mt-3 max-w-3xl px-4">
            <div className="flex items-center gap-2 rounded-md border border-violet-500/30 bg-violet-500/5 px-3 py-2 text-xs text-violet-700 dark:text-violet-300">
              <Sparkles className="h-3.5 w-3.5 shrink-0" />
              <span>
                Routeur : cette demande a été confiée à l'agent <strong>{chat.routedAgent}</strong>
              </span>
            </div>
          </div>
        )}

        <MessageList
          messages={chat.messages}
          currentParts={chat.currentParts}
          isLoading={chat.isLoading}
          onSuggestion={setInput}
          onDecide={chat.decide}
        />

        <Composer
          input={input}
          onInputChange={setInput}
          isLoading={chat.isLoading}
          onSend={sendMessage}
          onStop={chat.stop}
          providers={modelsData?.providers ?? []}
          model={model}
          onModelChange={setModelChoice}
          thinking={thinking}
          onThinkingChange={setThinking}
          useRag={useRag}
          onUseRagChange={setUseRag}
          usage={chat.usage}
        />
      </div>

      {workspaceDialogOpen && (
        <WorkspaceDialog
          initialPath={effectiveWorkspace}
          activeWorkspaceName={activeWorkspace?.name}
          onSave={saveWorkspace}
          onClose={() => setWorkspaceDialogOpen(false)}
        />
      )}
    </div>
  );
}
