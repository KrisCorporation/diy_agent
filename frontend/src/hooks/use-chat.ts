import { useEffect, useRef, useState } from "react";
import { api, type ChatStreamRequest, type Message, type Part, type UsageInfo } from "@/lib/api";
import { partsText } from "@/components/ai-elements/parts";
import { applyEvent, updateTool } from "@/lib/parts";

function assistantMessage(fields: Partial<Message>): Message {
  return {
    id: Date.now() + 1,
    role: "assistant",
    content: "",
    created_at: new Date().toISOString(),
    ...fields,
  };
}

/** State of the displayed conversation and of its running generation. */
export function useChat(onConversationsChanged: () => void) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [currentParts, setCurrentParts] = useState<Part[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  // Latest context-window usage reported by the server (SSE "usage" events)
  const [usage, setUsage] = useState<UsageInfo | null>(null);
  // Set when the router hands the turn to a different specialist agent
  const [routedAgent, setRoutedAgent] = useState<string | null>(null);
  // Read by async handlers, which would otherwise see a stale state
  const partsRef = useRef<Part[]>([]);
  // The running stream. Once replaced, its events are ignored.
  const streamRef = useRef<AbortController | null>(null);
  // The conversation being loaded, so that a late response is ignored
  const openingRef = useRef(0);

  const setParts = (parts: Part[]) => {
    partsRef.current = parts;
    setCurrentParts(parts);
  };

  const finish = (message?: Message) => {
    if (message) setMessages((prev) => [...prev, message]);
    setParts([]);
    setIsLoading(false);
    streamRef.current = null;
    onConversationsChanged();
  };

  /** Stop the generation; the server keeps the partial answer. */
  const abandon = () => {
    const controller = streamRef.current;
    streamRef.current = null;
    controller?.abort();
    openingRef.current += 1;
  };

  useEffect(() => () => streamRef.current?.abort(), []);

  const reset = () => {
    abandon();
    setMessages([]);
    setConversationId(null);
    setParts([]);
    setIsLoading(false);
    setUsage(null);
  };

  const open = async (id: number) => {
    reset();
    const opening = openingRef.current;
    try {
      const data = await api.chat.getConversation(id);
      if (opening !== openingRef.current) return;
      setMessages(data.messages);
      setConversationId(id);
    } catch (error) {
      console.error("Failed to load conversation:", error);
    }
  };

  const send = async (request: ChatStreamRequest) => {
    openingRef.current += 1;
    const controller = new AbortController();
    streamRef.current = controller;
    setMessages((prev) => [
      ...prev,
      {
        id: Date.now(),
        role: "user",
        content: request.message,
        created_at: new Date().toISOString(),
      },
    ]);
    setParts([]);
    setIsLoading(true);
    setUsage(null);
    setRoutedAgent(null);

    try {
      await api.chat.stream(
        { ...request, conversation_id: conversationId ?? undefined },
        (event) => {
          if (streamRef.current !== controller) return;
          if (event.type === "conversation") {
            setConversationId(event.conversation_id);
            onConversationsChanged();
          } else if (event.type === "usage") {
            setUsage(event);
          } else if (event.type === "agent_routed") {
            setRoutedAgent(event.agent_name);
          } else if (event.type === "done") {
            finish(
              assistantMessage({
                content: partsText(event.parts),
                reasoning: event.reasoning,
                tool_calls: event.tool_calls,
                parts: event.parts,
              })
            );
          } else if (event.type === "error") {
            throw new Error(event.message);
          } else {
            setParts(applyEvent(partsRef.current, event));
          }
        },
        controller.signal
      );
      if (streamRef.current === controller) throw new Error("Connexion interrompue");
    } catch (error) {
      if (streamRef.current !== controller) return;
      controller.abort();
      const message = error instanceof Error ? error.message : "Unknown error";
      const parts = [...partsRef.current, { type: "text" as const, content: `Error: ${message}` }];
      finish(assistantMessage({ content: partsText(parts), parts }));
    }
  };

  const stop = () => {
    const parts = partsRef.current;
    abandon();
    finish(
      parts.length > 0
        ? assistantMessage({ content: partsText(parts), parts })
        : undefined
    );
  };

  const decide = async (approvalId: string, approved: boolean) => {
    try {
      await api.chat.approve(approvalId, approved);
      setParts(
        updateTool(
          partsRef.current,
          (p) => p.approval_id === approvalId,
          { status: approved ? "running" : "denied" }
        )
      );
    } catch (error) {
      console.error("Failed to send the approval decision:", error);
    }
  };

  return { messages, conversationId, currentParts, isLoading, usage, routedAgent, open, reset, send, stop, decide };
}
