import type { AppConfig, DashboardStats, Message, StreamEvent, Task, TaskRun } from "./types";
import { uiError, uiLog } from "./debug";

/** macOS file pickers yield NFD Hangul. Uploads store and address NFC. */
function fileWithNfcName(file: File): File {
  const name = file.name.normalize("NFC");
  if (!name || name === file.name) return file;
  return new File([file], name, {
    type: file.type,
    lastModified: file.lastModified,
  });
}


export interface RagUploadResult {
  ok: boolean;
  file_name: string;
  s3_key: string;
  url?: string | null;
  message: string;
  sync?: {
    ingestion_job_id?: string;
    status?: string;
  };
}

export interface FileUploadResult {
  ok: boolean;
  file_name: string;
  s3_key: string;
  url: string;
  content_type?: string;
}

export interface LoadFileResult {
  ok: boolean;
  file_name: string;
  workspace_path: string;
  content_type?: string;
  bytes?: number;
}

export interface LlmGatewayConfig {
  url: string;
  configured: boolean;
  key_configured?: boolean;
}

export interface LlmGatewayVerifyResult {
  ok: boolean;
  message: string;
  models: string[];
  ui_models?: string[];
}

export interface KnowledgeWikiConfig {
  foundation_model_parser_enabled: boolean;
  parallel_processing_enabled: boolean;
}

export interface KnowledgeWikiDocument {
  filename?: string;
  display_name?: string;
  title?: string;
  original_filename?: string;
  status?: string;
  bytes?: number;
  md_bytes?: number;
  md_file?: string;
  md_path?: string;
  md_workspace_path?: string;
  md_url?: string;
  md_viewer_url?: string;
  md_available?: boolean;
  pdf_available?: boolean;
  pdf_api_url?: string;
  pdf_url?: string;
  created_at?: string;
  extracted_at?: string;
  error?: string;
}

export interface KnowledgeWikiListResult {
  documents: KnowledgeWikiDocument[];
  doc_count: number;
}

export interface KnowledgeWikiDistillStep {
  id: string;
  label: string;
  status: "pending" | "active" | "done" | "error" | string;
}

export interface KnowledgeWikiDistillResult {
  ok?: boolean;
  status?: string;
  message?: string | null;
  error?: string | null;
  phase?: string | null;
  steps?: KnowledgeWikiDistillStep[];
  progress?: {
    pct?: number | null;
    phase?: string | null;
    batch_i?: number | null;
    batch_n?: number | null;
    batches?: number | null;
  } | null;
  result?: {
    ok?: boolean;
    wiki_dir?: string;
    batches?: number;
    documents_filed?: number;
    resolved?: number;
    failures?: unknown[];
    pages?: string[];
    changes?: unknown;
  } | null;
  wiki_dir?: string;
  batches?: number;
  documents_filed?: number;
  resolved?: number;
  failures?: unknown[];
  pages?: string[];
  changes?: unknown;
  detail?: string;
}

export interface KnowledgeWikiStatus {
  status:
    | "idle"
    | "queued"
    | "running"
    | "ready"
    | "error"
    | "unchanged"
    | "empty"
    | string;
  message?: string | null;
  error?: string | null;
  progress?: {
    file?: string | null;
    file_i?: number | null;
    file_n?: number | null;
    page?: number | null;
    page_n?: number | null;
    pct?: number | null;
    aggregated?: boolean | null;
  } | null;
  foundation_model_parser_enabled?: boolean;
  parallel_processing_enabled?: boolean;
}

function formatHttpErrorMessage(status: number, body: string, statusText: string): string {
  const text = (body || "").trim();
  if (text) {
    try {
      const parsed = JSON.parse(text) as { detail?: string | { msg?: string }[] };
      if (typeof parsed.detail === "string" && parsed.detail) {
        return parsed.detail;
      }
    } catch {
      // HTML/gateway pages (CloudFront 504, ALB errors) are not JSON.
    }
    const lower = text.toLowerCase();
    if (lower.includes("<html") || lower.includes("<!doctype")) {
      if (status === 504 || lower.includes("504") || lower.includes("gateway timeout")) {
        return "요청 시간이 초과되었습니다. 선택한 항목 수를 줄이거나 잠시 후 다시 시도하세요.";
      }
      if (status === 502 || status === 503 || lower.includes("502") || lower.includes("503")) {
        return "서버에 일시적으로 연결할 수 없습니다. 잠시 후 다시 시도하세요.";
      }
      return `요청에 실패했습니다 (${status || "error"}). 잠시 후 다시 시도하세요.`;
    }
  }
  return text || statusText || `Request failed (${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = init?.method ?? "GET";
  uiLog(`api:${method} ${path}`);
  const res = await fetch(path, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    uiError(`api:${method} ${path} failed`, { status: res.status, body: text });
    throw new Error(formatHttpErrorMessage(res.status, text, res.statusText));
  }
  if (res.status === 204) {
    uiLog(`api:${method} ${path} -> 204`);
    return undefined as T;
  }
  const text = await res.text();
  if (!text) {
    uiLog(`api:${method} ${path} -> empty`);
    return undefined as T;
  }
  const data = JSON.parse(text) as T;
  uiLog(`api:${method} ${path} -> ok`);
  return data;
}

export interface SessionInfo {
  user_id: string;
  name?: string | null;
  picture?: string | null;
  llm_gateway_ready?: boolean;
}

export const api = {
  getSession: () => request<SessionInfo | null>("/api/session"),
  setSession: (credential: string) =>
    request<SessionInfo>("/api/session", {
      method: "POST",
      body: JSON.stringify({ credential }),
    }),
  setSessionWithAccessToken: (access_token: string) =>
    request<SessionInfo>("/api/session", {
      method: "POST",
      body: JSON.stringify({ access_token }),
    }),
  setLocalSession: (user_id: string) =>
    request<SessionInfo>("/api/session", {
      method: "POST",
      body: JSON.stringify({ user_id }),
    }),
  clearSession: () => request<void>("/api/session", { method: "DELETE" }),
  getConfig: () => request<AppConfig>("/api/config"),
  getNotionStatus: () =>
    request<{
      connected: boolean;
      fresh: boolean;
      expires_at?: number | null;
      updated_at?: string | null;
    }>("/api/session/notion"),
  getOAuthMcpAuthorizeUrl: (provider: "notion", write = false) =>
    request<{ url: string; manual?: boolean }>(
      `/api/session/${provider}/authorize${write ? "?write=true" : ""}`,
    ),
  exchangeOAuthMcp: (provider: "notion", url: string) =>
    request<{ connected: boolean; fresh: boolean }>(
      `/api/session/${provider}/exchange`,
      {
        method: "POST",
        body: JSON.stringify({ url }),
      },
    ),
  disconnectOAuthMcp: (provider: "notion") =>
    request<void>(`/api/session/${provider}`, { method: "DELETE" }),
  getAdminDashboard: () => request<DashboardStats>("/api/admin/dashboard"),
  getLlmGateway: () =>
    request<LlmGatewayConfig>("/api/config/llm-gateway"),
  verifyLlmGateway: (body: { url: string; key?: string }) =>
    request<LlmGatewayVerifyResult>("/api/config/llm-gateway/verify", {
      method: "POST",
      body: JSON.stringify({ url: body.url, key: body.key ?? "" }),
    }),
  listTasks: () => request<{ tasks: Task[] }>("/api/tasks"),
  createTask: (body: Partial<Task>) =>
    request<Task>("/api/tasks", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getTask: (id: string) => request<Task>(`/api/tasks/${id}`),
  patchTask: (id: string, body: Partial<Task>) =>
    request<Task>(`/api/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteTask: (id: string) =>
    request<{ ok: boolean }>(`/api/tasks/${id}`, { method: "DELETE" }),
  getMessages: (id: string) =>
    request<{ messages: Message[] }>(`/api/tasks/${id}/messages`),
  getTaskRun: (id: string) => request<TaskRun>(`/api/tasks/${id}/run`),
  cancelTaskRun: (id: string) =>
    request<{ ok: boolean; task_id: string; cancelled: boolean }>(
      `/api/tasks/${id}/cancel`,
      { method: "POST" },
    ),
  addMessage: (
    id: string,
    body: {
      role?: "assistant" | "user";
      content: string;
      images?: string[];
      tool_events?: Message["tool_events"];
    },
  ) =>
    request<Message>(`/api/tasks/${id}/messages`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getKnowledgeWikiConfig: () =>
    request<KnowledgeWikiConfig>("/api/knowledge-wiki/config"),
  putKnowledgeWikiConfig: (body: Partial<KnowledgeWikiConfig>) =>
    request<KnowledgeWikiConfig>("/api/knowledge-wiki/config", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  getKnowledgeWikiList: () =>
    request<KnowledgeWikiListResult>("/api/knowledge-wiki/list"),
  getKnowledgeWikiStatus: () =>
    request<KnowledgeWikiStatus>("/api/knowledge-wiki/status"),
  syncKnowledgeWiki: () =>
    request<KnowledgeWikiStatus>("/api/knowledge-wiki/sync", {
      method: "POST",
    }),
  distillKnowledgeWiki: (body?: {
    filenames?: string[];
    resolve_limit?: number;
    max_concurrency?: number;
  }) =>
    request<KnowledgeWikiDistillResult>("/api/knowledge-wiki/distill", {
      method: "POST",
      body: JSON.stringify(body ?? {}),
    }),
  getKnowledgeWikiDistillStatus: () =>
    request<KnowledgeWikiDistillResult>("/api/knowledge-wiki/distill/status"),
  uploadKnowledgeWikiFile: async (
    file: File,
    options?: { parse?: boolean },
  ): Promise<{ ok: boolean; document: KnowledgeWikiDocument }> => {
    uiLog("knowledge-wiki:upload start", { name: file.name, size: file.size });
    const form = new FormData();
    form.append("file", fileWithNfcName(file));
    form.append("original_filename", fileWithNfcName(file).name);
    const parse = options?.parse === false ? 0 : 1;
    const res = await fetch(`/api/knowledge-wiki/upload?parse=${parse}`, {
      method: "POST",
      credentials: "include",
      body: form,
    });
    if (!res.ok) {
      const text = await res.text();
      uiError("knowledge-wiki:upload failed", {
        status: res.status,
        body: text,
      });
      let message = text || res.statusText;
      try {
        const parsed = JSON.parse(text) as { detail?: string };
        if (typeof parsed.detail === "string" && parsed.detail) {
          message = parsed.detail;
        }
      } catch {
        // keep raw text
      }
      throw new Error(message);
    }
    const data = (await res.json()) as {
      ok: boolean;
      document: KnowledgeWikiDocument;
    };
    uiLog("knowledge-wiki:upload complete", data);
    return data;
  },
  deleteKnowledgeWikiDocument: (filename: string) =>
    request<{ ok: boolean }>(
      `/api/knowledge-wiki/${encodeURIComponent(filename)}`,
      { method: "DELETE" },
    ),
  uploadToRag: async (file: File): Promise<RagUploadResult> => {
    uiLog("rag:upload start", { name: file.name, size: file.size });
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/rag/upload", {
      method: "POST",
      credentials: "include",
      body: form,
    });
    if (!res.ok) {
      const text = await res.text();
      uiError("rag:upload failed", { status: res.status, body: text });
      let message = text || res.statusText;
      try {
        const parsed = JSON.parse(text) as { detail?: string };
        if (typeof parsed.detail === "string" && parsed.detail) {
          message = parsed.detail;
        }
      } catch {
        // keep raw text
      }
      throw new Error(message);
    }
    const data = (await res.json()) as RagUploadResult;
    uiLog("rag:upload complete", data);
    return data;
  },
  uploadFile: async (file: File): Promise<FileUploadResult> => {
    uiLog("file:upload start", { name: file.name, size: file.size, type: file.type });
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/files/upload", {
      method: "POST",
      credentials: "include",
      body: form,
    });
    if (!res.ok) {
      const text = await res.text();
      uiError("file:upload failed", { status: res.status, body: text });
      throw new Error(text || res.statusText);
    }
    const data = (await res.json()) as FileUploadResult;
    if (!data.url) {
      throw new Error("Upload succeeded but no URL was returned");
    }
    uiLog("file:upload complete", data);
    return data;
  },
  loadFile: async (file: File): Promise<LoadFileResult> => {
    file = fileWithNfcName(file);
    uiLog("file:load start", { name: file.name, size: file.size, type: file.type });
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/files/load", {
      method: "POST",
      credentials: "include",
      body: form,
    });
    if (!res.ok) {
      const text = await res.text();
      uiError("file:load failed", { status: res.status, body: text });
      let message = text || res.statusText;
      try {
        const parsed = JSON.parse(text) as { detail?: string };
        if (typeof parsed.detail === "string" && parsed.detail) {
          message = parsed.detail;
        }
      } catch {
        // keep raw text
      }
      throw new Error(message);
    }
    const data = (await res.json()) as LoadFileResult;
    if (!data.workspace_path) {
      throw new Error("Load succeeded but no workspace path was returned");
    }
    uiLog("file:load complete", data);
    return data;
  },
  streamChat: async function* (
    taskId: string,
    prompt: string,
    files: string[] = [],
    signal?: AbortSignal,
  ): AsyncGenerator<StreamEvent> {
    uiLog("chat:stream start", { taskId, prompt, files });
    const res = await fetch(`/api/tasks/${taskId}/chat`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, files }),
      signal,
    });
    if (!res.ok || !res.body) {
      const body = await res.text();
      uiError("chat:stream request failed", { status: res.status, body });
      throw new Error("Chat request failed. Please try again.");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let eventCount = 0;

    try {
      while (true) {
        if (signal?.aborted) {
          throw new DOMException("Aborted", "AbortError");
        }
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() ?? "";
        for (const part of parts) {
          const line = part
            .split("\n")
            .find((l) => l.startsWith("data:"));
          if (!line) continue;
          const payload = line.slice(5).trim();
          if (!payload) continue;
          const event = JSON.parse(payload) as StreamEvent;
          eventCount += 1;
          if (event.type === "token") {
            const text = event.data ?? "";
            uiLog("chat:sse token", { chars: text.length, preview: text.slice(0, 80) });
          } else if (event.type === "error") {
            uiError("chat:sse error", event);
          } else {
            uiLog(`chat:sse ${event.type}`, event);
          }
          yield event;
        }
      }
    } catch (err) {
      try {
        await reader.cancel();
      } catch {
        /* ignore cancel errors */
      }
      throw err;
    }

    uiLog("chat:stream end", { taskId, eventCount });
  },
};
