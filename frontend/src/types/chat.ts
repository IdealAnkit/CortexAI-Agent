import type { RetrievedContext, SourceCitation, ToolExecution } from "@/lib/api";

export type MessageRole = "user" | "assistant";

export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  sources?: SourceCitation[];
  contexts?: RetrievedContext[];
  toolExecutions?: ToolExecution[];
  toolStatus?: string;
}
