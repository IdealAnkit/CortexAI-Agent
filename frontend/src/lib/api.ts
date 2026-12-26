const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const VISITOR_ID_KEY = "cortexai_visitor_id";

// A random ID per browser, so each visitor only sees their own chats and documents.
function getVisitorId(): string {
  let id = localStorage.getItem(VISITOR_ID_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(VISITOR_ID_KEY, id);
  }
  return id;
}

function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-Visitor-ID", getVisitorId());
  return fetch(`${API_BASE_URL}${path}`, { ...init, headers });
}

export interface ConversationSummary {
  thread_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: Array<{ role: "user" | "assistant"; content: string; sources: SourceCitation[]; contexts: RetrievedContext[]; tool_executions: ToolExecution[] }>;
}

export interface SourceCitation {
  document_id: string;
  filename: string;
  page: number;
}

export interface RetrievedContext extends SourceCitation {
  chunk_order: number;
  text: string;
}

export interface ToolSource {
  title: string;
  url: string;
}

export interface ToolExecution {
  tool_name: string;
  display_name: string;
  input: Record<string, unknown>;
  output: Array<Record<string, unknown>>;
  sources: ToolSource[];
  execution_time_ms: number;
  success: boolean;
  error: string | null;
  fallback_from: string | null;
}

export interface StreamChatMetadata {
  sources: SourceCitation[];
  toolExecutions: ToolExecution[];
}

export type DocumentStatus = "processing" | "completed" | "failed";

export interface IndexedDocument {
  id: string;
  filename: string;
  original_filename: string;
  size: number;
  total_pages: number;
  total_chunks: number;
  upload_time: string;
  status: DocumentStatus;
  error_message: string | null;
}

export interface DocumentChunk {
  id: string;
  index: number;
  page: number | null;
  text: string;
  character_count: number;
}

export interface UploadDocumentResult {
  success: boolean;
  document_id: string;
  pages: number;
  chunks: number;
  message: string;
}

type ErrorPayload = { detail?: string };

async function toError(response: Response): Promise<Error> {
  const body = (await response.json().catch(() => ({}))) as ErrorPayload;
  return new Error(body.detail ?? `Request failed with status ${response.status}.`);
}

export async function streamChat(
  threadId: string,
  message: string,
  mode: "normal" | "documents",
  documentIds: string[],
  onChunk: (chunk: string) => void,
): Promise<StreamChatMetadata> {
  const response = await apiFetch("/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, thread_id: threadId, mode, document_ids: documentIds }),
  });

  if (!response.ok) throw await toError(response);
  if (!response.body) throw new Error("Streaming is not supported by this browser.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      onChunk(decoder.decode(value, { stream: true }));
    }
    const remainder = decoder.decode();
    if (remainder) onChunk(remainder);
    return {
      sources: parseSources(response.headers.get("X-RAG-Sources")),
      toolExecutions: parseToolExecutions(response.headers.get("X-Tool-Executions")),
    };
  } finally {
    reader.releaseLock();
  }
}

function parseToolExecutions(value: string | null): ToolExecution[] {
  if (!value) return [];
  try {
    const executions = JSON.parse(value) as unknown;
    return Array.isArray(executions) ? executions.filter(isToolExecution) : [];
  } catch {
    return [];
  }
}

function parseSources(value: string | null): SourceCitation[] {
  if (!value) return [];
  try {
    const sources = JSON.parse(value) as unknown;
    return Array.isArray(sources) ? sources.filter(isSourceCitation) : [];
  } catch {
    return [];
  }
}

function isSourceCitation(value: unknown): value is SourceCitation {
  return typeof value === "object" && value !== null
    && typeof (value as SourceCitation).document_id === "string"
    && typeof (value as SourceCitation).filename === "string"
    && typeof (value as SourceCitation).page === "number";
}

function isToolExecution(value: unknown): value is ToolExecution {
  return typeof value === "object" && value !== null
    && typeof (value as ToolExecution).tool_name === "string"
    && typeof (value as ToolExecution).display_name === "string"
    && typeof (value as ToolExecution).execution_time_ms === "number"
    && typeof (value as ToolExecution).success === "boolean"
    && Array.isArray((value as ToolExecution).output)
    && Array.isArray((value as ToolExecution).sources);
}

export async function listChats(): Promise<ConversationSummary[]> {
  const response = await apiFetch("/chats");
  if (!response.ok) throw await toError(response);
  return response.json() as Promise<ConversationSummary[]>;
}

export async function createChat(): Promise<ConversationDetail> {
  const response = await apiFetch("/chats", { method: "POST" });
  if (!response.ok) throw await toError(response);
  return response.json() as Promise<ConversationDetail>;
}

export async function getChat(threadId: string): Promise<ConversationDetail> {
  const response = await apiFetch(`/chats/${threadId}`);
  if (!response.ok) throw await toError(response);
  return response.json() as Promise<ConversationDetail>;
}

export async function deleteChat(threadId: string): Promise<void> {
  const response = await apiFetch(`/chats/${threadId}`, { method: "DELETE" });
  if (!response.ok) throw await toError(response);
}

export async function listDocuments(): Promise<IndexedDocument[]> {
  const response = await apiFetch("/documents");
  if (!response.ok) throw await toError(response);
  return response.json() as Promise<IndexedDocument[]>;
}

export async function deleteDocument(documentId: string): Promise<void> {
  const response = await apiFetch(`/documents/${documentId}`, { method: "DELETE" });
  if (!response.ok) throw await toError(response);
}

export async function getDocumentChunks(documentId: string): Promise<DocumentChunk[]> {
  const response = await apiFetch(`/documents/${documentId}/chunks`);
  if (!response.ok) throw await toError(response);
  return response.json() as Promise<DocumentChunk[]>;
}

export function uploadPdf(file: File, onProgress: (percent: number) => void): Promise<UploadDocumentResult> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const formData = new FormData();
    formData.append("file", file);
    request.open("POST", `${API_BASE_URL}/upload/pdf`);
    request.setRequestHeader("X-Visitor-ID", getVisitorId());
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    request.onerror = () => reject(new Error("Network error while uploading the PDF."));
    request.onload = () => {
      let body = {} as UploadDocumentResult & ErrorPayload;
      try {
        body = JSON.parse(request.responseText || "{}");
      } catch {
        // The hosting platform can answer with plain text, for example when a file is too large.
      }
      if (request.status >= 200 && request.status < 300) resolve(body);
      else reject(new Error(body.detail ?? "PDF upload failed."));
    };
    request.send(formData);
  });
}
