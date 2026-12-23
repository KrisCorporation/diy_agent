import type { Message, Part, StreamEvent } from "@/lib/api";

type ToolPart = Extract<Part, { type: "tool" }>;
type SubagentPart = Extract<Part, { type: "subagent" }>;

function updateSubagent(
  parts: Part[],
  subagentId: string,
  updates: Partial<SubagentPart>
): Part[] {
  return parts.map((p) =>
    p.type === "subagent" && p.id === subagentId ? { ...p, ...updates } : p
  );
}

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
    case "subagent_start":
      return [
        ...parts,
        {
          type: "subagent",
          id: event.subagent_id,
          task: event.task,
          agent_name: event.agent_name,
          status: "running",
          parts: [],
        },
      ];
    case "subagent_event":
      // Recurse: apply the nested event to the sub-agent's own parts list
      return parts.map((p) =>
        p.type === "subagent" && p.id === event.subagent_id
          ? { ...p, parts: applyEvent(p.parts, event.event) }
          : p
      );
    case "subagent_end":
      return updateSubagent(parts, event.subagent_id, {
        status: "done",
        result: event.result,
        ...(event.duration_ms != null ? { duration_ms: event.duration_ms } : {}),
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
