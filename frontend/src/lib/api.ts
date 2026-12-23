/** API client for backend communication */

const API_BASE = "/api";

export interface SourceDocument {
  content: string;
  score: number;
  metadata: Record<string, unknown>;
}

export type Part =
  | { type: "text"; content: string }
  | { type: "reasoning"; content: string }
  | { type: "sources"; documents: SourceDocument[] }
  | {
      type: "tool";
      name: string;
      args: Record<string, unknown>;
      id?: string;
      status: "running" | "done" | "denied" | "awaiting_approval";
      result?: string;
      approval_id?: string;
      diff?: string;
    }
  | {
      type: "subagent";
      id: string;
      task: string;
      agent_name?: string;
      status: "running" | "done";
      parts: Part[]; // nested trace of the sub-agent run
      result?: string;
      duration_ms?: number;
    };

export interface Message {
  id: number;
  role: "user" | "assistant" | "tool";
  content: string;
  reasoning?: string;
  tool_calls?: { name: string; args: Record<string, unknown> }[];
  parts?: Part[];
  created_at: string;
}

export interface UsageInfo {
  phase: "before" | "after";
  context_window: number;
  budget?: number;
  estimated_input_tokens?: number;
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
  dropped_turns?: number;
  shortened_tools?: number;
}

export type StreamEvent =
  | { type: "conversation"; conversation_id: number; agent_id?: number }
  | { type: "agent_routed"; agent_id: number; agent_name: string }
  | { type: "token" | "reasoning"; content: string }
  | { type: "sources"; documents: SourceDocument[] }
  | { type: "tool_call"; name: string; args: Record<string, unknown>; id: string }
  | { type: "approval_request"; approval_id: string; id: string; diff?: string }
  | { type: "tool_result"; id: string; result: string; denied: boolean }
  | { type: "subagent_start"; subagent_id: string; task: string; id: string; agent_name?: string }
  | { type: "subagent_event"; subagent_id: string; event: StreamEvent }
  | { type: "subagent_end"; subagent_id: string; result: string; duration_ms?: number }
  | ({ type: "usage" } & UsageInfo)
  | {
      type: "done";
      conversation_id: number;
      tool_calls: NonNullable<Message["tool_calls"]>;
      reasoning: string;
      parts: Part[];
    }
  | { type: "error"; message: string };

export interface ChatStreamRequest {
  message: string;
  conversation_id?: number;
  agent_id?: number;
  provider?: string;
  model?: string;
  reasoning?: boolean;
  use_rag?: boolean;
  workspace?: string;
  workspace_id?: number;
  auto_route?: boolean;
}

export interface Conversation {
  id: number;
  title: string;
  agent_id: number;
  workspace: string;
  workspace_id: number | null;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface Workspace {
  id: number;
  name: string;
  path: string;
  chat_count: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface Agent {
  id: number;
  name: string;
  description: string;
  system_prompt: string;
  provider: string;
  model: string;
  temperature: number | null; // null = the model's own
  tools: string[] | null; // null = every tool, [] = no tool
  workspace: string;
  created_at: string;
  updated_at: string;
}

export interface AgentCreate {
  name: string;
  description?: string;
  system_prompt?: string;
  provider?: string;
  model?: string;
  temperature?: number | null;
  tools?: string[] | null; // null = every tool, [] = no tool
  workspace?: string;
}

export interface Tool {
  name: string;
  description: string;
  source: "local" | "mcp";
  schema?: Record<string, unknown>;
  requires_approval: boolean;
}

export interface ModelInfo {
  name: string;
  size?: number;
  description?: string;
}

export interface ProviderInfo {
  name: string;
  display_name: string;
  models: ModelInfo[];
  configured: boolean;
  current_model: string;
}

export interface ModelsResponse {
  providers: ProviderInfo[];
  active_provider: string;
}

export interface Settings {
  llm_provider: string;
  ollama_base_url: string;
  ollama_model: string;
  ollama_embed_model: string;
  mistral_model: string;
  mistral_embed_model: string;
  mistral_configured: boolean;
}

export interface SettingsUpdate {
  llm_provider?: string;
  ollama_model?: string;
  ollama_embed_model?: string;
  mistral_model?: string;
  mistral_embed_model?: string;
  mistral_api_key?: string;
}

export interface MemoryDocument {
  id: string;
  content: string;
  metadata: Record<string, unknown>;
}

export interface SearchResult {
  content: string;
  metadata: Record<string, unknown>;
  score: number;
}

async function fetchAPI<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: "Unknown error" }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

export const api = {
  // Chat
  chat: {
    /** Read the SSE stream; rejects on HTTP errors, network errors and abort. */
    stream: async (
      data: ChatStreamRequest,
      onEvent: (event: StreamEvent) => void,
      signal?: AbortSignal
    ) => {
      const response = await fetch(`${API_BASE}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
        signal,
      });
      if (!response.ok || !response.body) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || `HTTP ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) return;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (line.startsWith("data: ")) {
            onEvent(JSON.parse(line.slice(6)) as StreamEvent);
          }
        }
      }
    },

    listConversations: (workspaceId?: number) =>
      fetchAPI<Conversation[]>(
        `/chat/conversations${workspaceId ? `?workspace_id=${workspaceId}` : ""}`
      ),

    getConversation: (id: number) =>
      fetchAPI<ConversationDetail>(`/chat/conversations/${id}`),

    deleteConversation: (id: number) =>
      fetchAPI<{ status: string }>(`/chat/conversations/${id}`, {
        method: "DELETE",
      }),

    updateConversation: (
      id: number,
      data: { title?: string; workspace?: string; workspace_id?: number }
    ) =>
      fetchAPI<{ id: number; title: string; workspace: string; workspace_id: number }>(
        `/chat/conversations/${id}`,
        { method: "PATCH", body: JSON.stringify(data) }
      ),

    approve: (approvalId: string, approved: boolean) =>
      fetchAPI<{ status: string; tool: string }>(`/chat/approve/${approvalId}`, {
        method: "POST",
        body: JSON.stringify({ approved }),
      }),
  },

  // Agents
  agents: {
    list: () => fetchAPI<Agent[]>("/agents/"),
    get: (id: number) => fetchAPI<Agent>(`/agents/${id}`),
    create: (data: AgentCreate) =>
      fetchAPI<Agent>("/agents/", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    update: (id: number, data: Partial<AgentCreate>) =>
      fetchAPI<Agent>(`/agents/${id}`, {
        method: "PUT",
        body: JSON.stringify(data),
      }),
    delete: (id: number) =>
      fetchAPI<{ status: string }>(`/agents/${id}`, { method: "DELETE" }),
    duplicate: (id: number) =>
      fetchAPI<Agent>(`/agents/${id}/duplicate`, { method: "POST" }),
  },

  // Tools
  tools: {
    list: () => fetchAPI<{ tools: Tool[] }>("/tools/"),
    execute: (name: string, args: Record<string, unknown>, confirmed = false) =>
      fetchAPI<{ success: boolean; result?: unknown; error?: string }>(
        "/tools/execute",
        {
          method: "POST",
          body: JSON.stringify({ name, arguments: args, confirmed }),
        }
      ),
  },

  // Models & Settings
  models: {
    list: () => fetchAPI<ModelsResponse>("/models"),
    listByProvider: (provider: string) =>
      fetchAPI<{ provider: string; models: ModelInfo[] }>(`/models/${provider}`),
  },

  settings: {
    get: () => fetchAPI<Settings>("/settings"),
    update: (data: SettingsUpdate) =>
      fetchAPI<{ success: boolean; settings: Settings }>("/settings", {
        method: "PUT",
        body: JSON.stringify(data),
      }),
  },

  // Memory/RAG
  memory: {
    add: (text: string, metadata?: Record<string, unknown>, collection?: string) =>
      fetchAPI<{ success: boolean; chunks_added: number }>("/memory/add", {
        method: "POST",
        body: JSON.stringify({ text, metadata, collection }),
      }),
    search: (query: string, k?: number, collection?: string) =>
      fetchAPI<{ results: SearchResult[] }>("/memory/search", {
        method: "POST",
        body: JSON.stringify({ query, k, collection }),
      }),
    listDocuments: (collection?: string) =>
      fetchAPI<{ documents: MemoryDocument[] }>(
        `/memory/documents?collection=${collection || "default"}`
      ),
    deleteCollection: (collection: string) =>
      fetchAPI<{ success: boolean }>(`/memory/collection/${collection}`, {
        method: "DELETE",
      }),
    upload: async (file: File, collection?: string) => {
      const formData = new FormData();
      formData.append("file", file);
      const response = await fetch(
        `${API_BASE}/memory/upload?collection=${collection || "default"}`,
        { method: "POST", body: formData }
      );
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || `HTTP ${response.status}`);
      }
      return response.json();
    },
  },

  // Workspaces
  workspaces: {
    list: () => fetchAPI<Workspace[]>("/workspaces/"),
    create: (data: { name: string; path: string }) =>
      fetchAPI<Workspace>("/workspaces/", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    update: (id: number, data: { name?: string; path?: string }) =>
      fetchAPI<Workspace>(`/workspaces/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      }),
    delete: (id: number) =>
      fetchAPI<{ status: string }>(`/workspaces/${id}`, { method: "DELETE" }),
  },

  // Files (folder browser)
  files: {
    browse: (path?: string) =>
      fetchAPI<{
        path: string;
        parent: string | null;
        is_home: boolean;
        directories: { name: string; path: string }[];
        truncated: boolean;
      }>(`/files/browse${path ? `?path=${encodeURIComponent(path)}` : ""}`),
  },

  // Health
  health: () =>
    fetchAPI<{
      status: string;
      provider: string;
      ollama: string;
      mistral_configured: boolean;
    }>("/health"),
};
