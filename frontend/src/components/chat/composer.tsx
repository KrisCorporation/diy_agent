import { useState } from "react";
import { ArrowUpIcon, BookOpen, Brain, Square } from "lucide-react";
import { ModelSelector } from "@/components/ai-elements/model-selector";
import { ContextIndicator } from "@/components/chat/context-indicator";
import type { UsageInfo } from "@/lib/api";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from "@/components/ui/input-group";
import type { ProviderInfo } from "@/lib/api";
import { cn } from "@/lib/utils";

export function Composer({
  input,
  onInputChange,
  isLoading,
  onSend,
  onStop,
  providers,
  model,
  onModelChange,
  thinking,
  onThinkingChange,
  useRag,
  onUseRagChange,
  usage,
}: {
  input: string;
  onInputChange: (value: string) => void;
  isLoading: boolean;
  onSend: () => void;
  onStop: () => void;
  providers: ProviderInfo[];
  model: string;
  onModelChange: (value: string) => void;
  thinking: boolean;
  onThinkingChange: (value: boolean) => void;
  useRag: boolean;
  onUseRagChange: (value: boolean) => void;
  usage: UsageInfo | null;
}) {
  const [isComposing, setIsComposing] = useState(false);

  return (
    <div className="p-4 border-t">
      <div className="max-w-3xl mx-auto">
        <InputGroup>
          <InputGroupTextarea
            value={input}
            onChange={(e) => onInputChange(e.target.value)}
            onCompositionStart={() => setIsComposing(true)}
            onCompositionEnd={() => setIsComposing(false)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !isComposing) {
                e.preventDefault();
                onSend();
              }
            }}
            placeholder="Ask the agent anything…"
            disabled={isLoading}
          />
          <InputGroupAddon align="block-end">
            <ModelSelector providers={providers} value={model} onValueChange={onModelChange} />
            <InputGroupButton
              size="sm"
              className={cn("gap-1.5", thinking && "text-amber-600 dark:text-amber-400")}
              onClick={() => onThinkingChange(!thinking)}
              aria-pressed={thinking}
              title="Activer le raisonnement (modèles compatibles)"
            >
              <Brain />
              <span className="hidden sm:inline">Thinking</span>
            </InputGroupButton>
            <InputGroupButton
              size="sm"
              className={cn("gap-1.5", useRag && "text-emerald-600 dark:text-emerald-400")}
              onClick={() => onUseRagChange(!useRag)}
              aria-pressed={useRag}
              title="Toggle knowledge base (RAG)"
            >
              <BookOpen />
              <span className="hidden sm:inline">RAG</span>
            </InputGroupButton>
            {isLoading ? (
              <InputGroupButton
                type="button"
                variant="default"
                size="icon-sm"
                className="ml-auto"
                onClick={onStop}
                title="Stop generation"
              >
                <Square className="fill-current" />
              </InputGroupButton>
            ) : (
              <InputGroupButton
                type="submit"
                variant="default"
                size="icon-sm"
                // Not `disabled`: that would grey out the whole input group
                className={cn("ml-auto", !input.trim() && "opacity-50")}
                onClick={onSend}
                aria-disabled={!input.trim()}
              >
                <ArrowUpIcon />
              </InputGroupButton>
            )}
          </InputGroupAddon>
        </InputGroup>
        <div className="mt-2 flex items-center justify-between gap-2">
          <p className="text-xs text-muted-foreground">
            Press Enter to send, Shift+Enter for new line
          </p>
          <ContextIndicator usage={usage} />
        </div>
      </div>
    </div>
  );
}
