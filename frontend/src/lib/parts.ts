import type { Message, Part, StreamEvent } from "@/lib/api";

type ToolPart = Extract<Part, { type: "tool" }>;

function append(parts: Part[], type: "text" | "reasoning", content: string): Part[] {
  const last = parts[parts.length - 1];
  if (last?.type === type) {
    return [...parts.slice(0, -1), { type, content: last.content + content }];
  }
  return [...parts, { type, content }];
}

export function updateTool(
  parts: Part[],
  match: (part: ToolPart) => boolean,
  updates: Partial<ToolPart>
): Part[] {
  return parts.map((p) => (p.type === "tool" && match(p) ? { ...p, ...updates } : p));
}

/** Apply one stream event, keeping the chronological order. */
export function applyEvent(parts: Part[], event: StreamEvent): Part[] {
  switch (event.type) {
    case "token":
      return append(parts, "text", event.content);
    case "reasoning":
      return append(parts, "reasoning", event.content);
    case "sources":
      return [...parts, { type: "sources", documents: event.documents }];
    case "tool_call":
      return [
        ...parts,
        { type: "tool", name: event.name, args: event.args, id: event.id, status: "running" },
      ];
    case "approval_request":
      return updateTool(parts, (p) => p.id === event.id, {
        status: "awaiting_approval",
        approval_id: event.approval_id,
        ...(event.diff ? { diff: event.diff } : {}),
      });
    case "tool_result":
      return updateTool(parts, (p) => p.id === event.id, {
        status: event.denied ? "denied" : "done",
        result: event.result,
      });
    default:
      return parts;
  }
}

/** Parts of a stored message, rebuilt from legacy fields if needed. */
export function messageParts(message: Message): Part[] {
  if (message.parts && message.parts.length > 0) return message.parts;
  const parts: Part[] = [];
  if (message.reasoning) parts.push({ type: "reasoning", content: message.reasoning });
  for (const call of message.tool_calls || []) {
    parts.push({ type: "tool", name: call.name, args: call.args, status: "done" });
  }
  if (message.content) parts.push({ type: "text", content: message.content });
  return parts;
}
