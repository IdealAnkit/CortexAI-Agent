import { BookOpenText, Bot, Calculator, Check, CircleAlert, Copy, FileText, Github, Globe2, Layers3, Wrench, Youtube, UserRound } from "lucide-react";
import { useState } from "react";

import { MessageContent } from "@/components/chat/message-content";
import { cn } from "@/lib/utils";
import type { ChatMessage } from "@/types/chat";

interface MessageBubbleProps { message: ChatMessage; }

function ToolIcon({ name }: { name: string }) {
  if (name === "calculator") return <Calculator size={13} />;
  if (name === "wikipedia") return <BookOpenText size={13} />;
  if (name === "github") return <Github size={13} />;
  if (name === "youtube") return <Youtube size={13} />;
  if (name === "tavily" || name === "duckduckgo") return <Globe2 size={13} />;
  return <Wrench size={13} />;
}

export function MessageBubble({ message }: MessageBubbleProps) {
  const isUser = message.role === "user";
  const [isCopied, setIsCopied] = useState(false);

  async function copyResponse() {
    try {
      await navigator.clipboard.writeText(message.content);
      setIsCopied(true);
      window.setTimeout(() => setIsCopied(false), 1_800);
    } catch {
      setIsCopied(false);
    }
  }

  return (
    <article className={cn("flex items-end gap-3", isUser ? "flex-row-reverse" : "")}>
      <div className={cn("grid size-9 shrink-0 place-items-center rounded-xl border border-white/10 shadow-lg", isUser ? "bg-zinc-800" : "bg-violet-500 shadow-violet-950/30")}>
        {isUser ? <UserRound size={16} /> : <Bot size={16} />}
      </div>
      <div className="max-w-[82%] sm:max-w-[44rem]">
        <div className={cn("px-4 py-3 text-[15px] leading-7 sm:px-5 sm:py-4", isUser ? "whitespace-pre-wrap rounded-2xl rounded-br-md bg-gradient-to-br from-violet-500 to-violet-600 text-white shadow-lg shadow-violet-950/25" : "rounded-2xl rounded-bl-md border border-white/[0.07] bg-zinc-900/85 text-zinc-100 shadow-lg shadow-black/15")}>
          {message.content ? (isUser ? message.content : <MessageContent content={message.content} />) : message.toolStatus ? <span className="inline-flex items-center gap-2 text-sm text-zinc-300"><span className="size-2 animate-pulse rounded-full bg-violet-300" />{message.toolStatus}</span> : <span className="inline-block size-2 animate-pulse rounded-full bg-zinc-400" aria-label="CortexAI-Agent is typing" />}
        </div>
        {!isUser && (message.content || message.toolExecutions?.length) && (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void copyResponse()}
              className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-zinc-500 transition hover:bg-white/[0.07] hover:text-zinc-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-400"
              aria-label="Copy AI response"
            >
              {isCopied ? <Check size={13} className="text-emerald-400" /> : <Copy size={13} />}
              {isCopied ? "Copied" : "Copy response"}
            </button>
            {message.sources?.map((source) => (
              <a
                key={`${source.document_id}-${source.page}`}
                href={`#document-${source.document_id}`}
                className="inline-flex items-center gap-1 rounded-md border border-violet-400/15 bg-violet-500/10 px-2 py-1 text-xs text-violet-200 transition hover:bg-violet-500/20"
                title={`Open ${source.filename} when document preview is available`}
              >
                <FileText size={12} /> {source.filename} <span className="text-violet-300/70">• Page {source.page}</span>
              </a>
            ))}
            {message.toolExecutions?.map((execution, index) => (
              <span key={`${execution.tool_name}-${index}`} className={cn("inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs", execution.success ? "border-cyan-400/15 bg-cyan-500/10 text-cyan-200" : "border-red-400/15 bg-red-500/10 text-red-200")}>
                {execution.success ? <ToolIcon name={execution.tool_name} /> : <CircleAlert size={13} />}
                {execution.display_name}{execution.fallback_from ? " (fallback)" : ""}
              </span>
            ))}
          </div>
        )}
        {!isUser && message.toolExecutions?.length ? (
          <details className="mt-3 overflow-hidden rounded-xl border border-cyan-400/15 bg-cyan-500/[0.05]">
            <summary className="flex cursor-pointer items-center gap-2 px-3 py-2 text-xs font-medium text-cyan-100 transition hover:bg-cyan-500/[0.08]"><Wrench size={14} /> View tool activity</summary>
            <div className="space-y-2 border-t border-cyan-400/10 p-2">
              {message.toolExecutions.map((execution, index) => (
                <div key={`${execution.tool_name}-${index}`} className="rounded-lg border border-white/[0.07] bg-zinc-950/55 p-3 text-xs">
                  <div className="flex items-center justify-between gap-3 text-zinc-200"><span className="inline-flex items-center gap-1.5"><ToolIcon name={execution.tool_name} />{execution.display_name}</span><span className="text-zinc-500">{Math.round(execution.execution_time_ms)} ms</span></div>
                  <p className="mt-2 break-words text-zinc-500">Input: {JSON.stringify(execution.input)}</p>
                  <p className={cn("mt-2", execution.success ? "text-zinc-400" : "text-red-300")}>{execution.success ? JSON.stringify(execution.output, null, 2) : execution.error}</p>
                  {execution.sources.length ? <div className="mt-2 flex flex-wrap gap-2">{execution.sources.map((source) => <a key={source.url} href={source.url} target="_blank" rel="noreferrer" className="text-cyan-300 hover:text-cyan-200 hover:underline">{source.title}</a>)}</div> : null}
                </div>
              ))}
            </div>
          </details>
        ) : null}
        {!isUser && message.contexts?.length ? (
          <details className="mt-3 overflow-hidden rounded-xl border border-violet-400/15 bg-violet-500/[0.06]">
            <summary className="flex cursor-pointer items-center gap-2 px-3 py-2 text-xs font-medium text-violet-200 transition hover:bg-violet-500/[0.08]"><Layers3 size={14} /> View {message.contexts.length} chunk{message.contexts.length === 1 ? "" : "s"} sent to AI</summary>
            <div className="space-y-2 border-t border-violet-400/10 p-2">
              {message.contexts.map((context) => (
                <details key={`${context.document_id}-${context.chunk_order}`} className="rounded-lg border border-white/[0.07] bg-zinc-950/55">
                  <summary className="cursor-pointer px-3 py-2 text-xs text-zinc-300">Chunk {context.chunk_order} <span className="text-zinc-500">· {context.filename} · Page {context.page}</span></summary>
                  <p className="max-h-56 overflow-y-auto whitespace-pre-wrap border-t border-white/[0.07] px-3 py-3 text-xs leading-5 text-zinc-400">{context.text}</p>
                </details>
              ))}
            </div>
          </details>
        ) : null}
      </div>
    </article>
  );
}
