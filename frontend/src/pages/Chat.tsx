import { useCallback, useEffect, useState } from "react";
import { Bot, FolderOpen } from "lucide-react";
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
  const [agentChoice, setAgentChoice] = useState("auto"); // "auto" = router picks the agent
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
  // New chat: "auto" lets the router pick the agent; an existing chat keeps its agent
  const isAuto = !conversation && agentChoice === "auto";
  const agentId = conversation
    ? String(conversation.agent_id)
    : isAuto
      ? ""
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
      agent_id: isAuto ? undefined : agentId ? Number(agentId) : undefined,
      auto_route: isAuto,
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

            <Select
              value={conversation ? String(conversation.agent_id) : agentChoice}
              onValueChange={(value) => {
                setAgentChoice(value);
                setModelChoice("");
              }}
              disabled={chat.conversationId !== null}
            >
              <SelectTrigger className="w-32 h-8 text-xs">
                <Bot className="h-3.5 w-3.5 mr-1.5" />
                <SelectValue placeholder="Agent" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="auto">✨ Auto</SelectItem>
                {agents.map((a) => (
                  <SelectItem key={a.id} value={String(a.id)}>
                    {a.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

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
