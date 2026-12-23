import { Bot, User } from "lucide-react";
import type { Message as MessageType, Part } from "@/lib/api";
import {
  Message,
  MessageAvatar,
  MessageContent,
} from "@/components/ui/message";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import {
  MessageScrollerProvider,
  MessageScroller,
  MessageScrollerViewport,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerButton,
} from "@/components/ui/message-scroller";
import { PartsTrace, partsText } from "@/components/ai-elements/parts";
import { Markdown } from "@/components/ai-elements/markdown";
import { messageParts } from "@/lib/parts";

const SUGGESTIONS = [
  "What time is it?",
  "Calculate 15 * 7 + 3",
  "Run 'ls -la' with bash",
];

export function MessageList({
  messages,
  currentParts,
  isLoading,
  onSuggestion,
  onDecide,
}: {
  messages: MessageType[];
  currentParts: Part[];
  isLoading: boolean;
  onSuggestion: (text: string) => void;
  onDecide: (approvalId: string, approved: boolean) => void;
}) {
  const currentText = partsText(currentParts);
  const hasNonTextParts = currentParts.some((p) => p.type !== "text");
  const isStreamingText =
    isLoading && currentParts[currentParts.length - 1]?.type === "text";

  return (
        <MessageScrollerProvider autoScroll>
          <MessageScroller className="flex-1">
            <MessageScrollerViewport>
              <MessageScrollerContent className="max-w-3xl mx-auto w-full px-4 py-6">
            {messages.length === 0 && currentParts.length === 0 && (
              <div className="text-center py-16">
                <Bot className="h-10 w-10 mx-auto mb-4 text-muted-foreground/50" />
                <h3 className="text-lg font-medium mb-1">What should we build?</h3>
                <p className="text-sm text-muted-foreground mb-6">
                  The agent can use tools to answer your questions.
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((suggestion) => (
                    <button
                      key={suggestion}
                      onClick={() => onSuggestion(suggestion)}
                      className="text-xs px-3 py-1.5 rounded-full border bg-muted/50 hover:bg-muted transition-colors"
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((message) => {
              const parts = messageParts(message);
              const text = partsText(parts);
              const traceParts = parts.filter((p) => p.type !== "text");

              return (
                <MessageScrollerItem
                  key={message.id}
                  messageId={String(message.id)}
                  scrollAnchor={message.role === "user"}
                >
                <Message
                  align={message.role === "user" ? "end" : "start"}
                >
                  <MessageAvatar>
                    {message.role === "user" ? (
                      <User className="h-4 w-4 p-1.5 box-content" />
                    ) : (
                      <Bot className="h-4 w-4 p-1.5 box-content" />
                    )}
                  </MessageAvatar>
                  <MessageContent>
                    {/* Chronological trace: reasoning → tools → ... */}
                    {message.role === "assistant" && traceParts.length > 0 && (
                      <PartsTrace parts={parts} />
                    )}

                    {/* Text content */}
                    {(text || message.role === "user") && (
                      <Bubble
                        variant={message.role === "user" ? "default" : "ghost"}
                        align={message.role === "user" ? "end" : "start"}
                      >
                        <BubbleContent>
                          {message.role === "user" ? (
                            <p className="whitespace-pre-wrap">{message.content}</p>
                          ) : (
                            <Markdown>{text}</Markdown>
                          )}
                        </BubbleContent>
                      </Bubble>
                    )}
                  </MessageContent>
                </Message>
                </MessageScrollerItem>
              );
            })}

            {/* Current streaming turn */}
            {currentParts.length > 0 && (
              <MessageScrollerItem messageId="current" scrollAnchor>
              <Message align="start">
                <MessageAvatar>
                  <Bot className="h-4 w-4 p-1.5 box-content" />
                </MessageAvatar>
                <MessageContent>
                  {/* Chronological trace (text parts rendered below as bubble) */}
                  {hasNonTextParts && (
                    <PartsTrace
                      parts={currentParts}
                      streaming={isLoading}
                      onApprove={(id) => onDecide(id, true)}
                      onDeny={(id) => onDecide(id, false)}
                    />
                  )}

                  {/* Streaming text */}
                  {currentText && (
                    <Bubble variant="ghost">
                      <BubbleContent>
                        <Markdown isAnimating={isStreamingText}>
                          {currentText}
                        </Markdown>
                        {isStreamingText && (
                          <span className="animate-pulse">▊</span>
                        )}
                      </BubbleContent>
                    </Bubble>
                  )}
                </MessageContent>
              </Message>
              </MessageScrollerItem>
            )}

            {/* Thinking indicator when nothing yet */}
            {isLoading && currentParts.length === 0 && (
              <MessageScrollerItem messageId="thinking">
                <Message align="start">
                  <MessageAvatar>
                    <Bot className="h-4 w-4 p-1.5 box-content" />
                  </MessageAvatar>
                  <MessageContent>
                    <PartsTrace
                      parts={[{ type: "reasoning", content: "" }]}
                      streaming
                    />
                  </MessageContent>
                </Message>
              </MessageScrollerItem>
            )}
              </MessageScrollerContent>
            </MessageScrollerViewport>
            <MessageScrollerButton />
          </MessageScroller>
        </MessageScrollerProvider>
  );
}
