import { useCallback, useEffect, useRef, useState } from "react";
import { BrainCircuit, Files, PanelLeftOpen, SquarePen } from "lucide-react";

import { ChatComposer } from "@/components/chat/chat-composer";
import { ChatSidebar } from "@/components/chat/chat-sidebar";
import { ChatWindow } from "@/components/chat/chat-window";
import { DocumentsPage } from "@/components/documents/documents-page";
import { Button } from "@/components/ui/button";
import { createChat, deleteChat, getChat, listChats, listDocuments, streamChat, type ConversationSummary, type IndexedDocument } from "@/lib/api";
import type { ChatMessage } from "@/types/chat";

function createMessage(role: ChatMessage["role"], content: string): ChatMessage {
  return { id: crypto.randomUUID(), role, content };
}

type WorkspaceView = "chat" | "documents";

export function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [threadId, setThreadId] = useState("");
  const [chats, setChats] = useState<ConversationSummary[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<WorkspaceView>("chat");
  const [chatMode, setChatMode] = useState<"normal" | "documents">("normal");
  const [availableDocuments, setAvailableDocuments] = useState<IndexedDocument[]>([]);
  const [selectedDocumentIds, setSelectedDocumentIds] = useState<string[]>([]);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const hasInitialized = useRef(false);

  const loadChats = useCallback(async (selectFirst = true) => {
    try {
      const savedChats = await listChats();
      setChats(savedChats);
      if (!selectFirst) return;

      if (savedChats.length > 0) {
        const chat = await getChat(savedChats[0].thread_id);
        setThreadId(chat.thread_id);
        setMessages(chat.messages.map((message) => ({ ...createMessage(message.role, message.content), sources: message.sources, contexts: message.contexts, toolExecutions: message.tool_executions })));
      } else {
        const chat = await createChat();
        setThreadId(chat.thread_id);
        setChats([chat]);
        setMessages([]);
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load saved chats.");
    }
  }, []);

  useEffect(() => {
    if (hasInitialized.current) return;
    hasInitialized.current = true;
    void loadChats();
  }, [loadChats]);

  useEffect(() => {
    if (chatMode !== "documents") return;
    void listDocuments()
      .then((documents) => setAvailableDocuments(documents.filter((document) => document.status === "completed")))
      .catch(() => setAvailableDocuments([]));
  }, [chatMode]);

  async function sendMessage() {
    const content = input.trim();
    if (!content || isLoading || !threadId) return;

    const userMessage = createMessage("user", content);
    const assistantMessage = { ...createMessage("assistant", ""), toolStatus: "Planning response..." };
    setInput("");
    setError(null);
    setIsLoading(true);
    setMessages((current) => [...current, userMessage, assistantMessage]);

    try {
      const metadata = await streamChat(threadId, content, chatMode, chatMode === "documents" ? selectedDocumentIds : [], (chunk) => {
        setMessages((current) => current.map((message) => (
          message.id === assistantMessage.id ? { ...message, content: message.content + chunk } : message
        )));
      });
      setMessages((current) => current.map((message) => (
        message.id === assistantMessage.id ? { ...message, sources: metadata.sources, toolExecutions: metadata.toolExecutions, toolStatus: undefined } : message
      )));
      if (chatMode === "documents" || metadata.toolExecutions.length > 0) {
        const savedChat = await getChat(threadId);
        const savedAssistant = savedChat.messages.at(-1);
        if (savedAssistant?.role === "assistant") {
          setMessages((current) => current.map((message) => (
            message.id === assistantMessage.id ? { ...message, sources: savedAssistant.sources, contexts: savedAssistant.contexts, toolExecutions: savedAssistant.tool_executions } : message
          )));
        }
      }
      await loadChats(false);
    } catch (requestError) {
      const message = requestError instanceof Error ? requestError.message : "Something went wrong. Please try again.";
      setError(message);
      setMessages((current) => current.filter((item) => item.id !== assistantMessage.id));
    } finally {
      setIsLoading(false);
    }
  }

  async function startNewChat() {
    if (isLoading) return;
    try {
      const chat = await createChat();
      setThreadId(chat.thread_id);
      setMessages([]);
      setChats((current) => [chat, ...current]);
      setError(null);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not create a new chat.");
    }
  }

  async function selectChat(nextThreadId: string) {
    if (isLoading || nextThreadId === threadId) return;
    try {
      const chat = await getChat(nextThreadId);
      setThreadId(chat.thread_id);
      setMessages(chat.messages.map((message) => ({ ...createMessage(message.role, message.content), sources: message.sources, contexts: message.contexts, toolExecutions: message.tool_executions })));
      setError(null);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not open this chat.");
    }
  }

  async function removeChat(threadIdToDelete: string) {
    if (isLoading || !window.confirm("Delete this chat permanently?")) return;

    try {
      await deleteChat(threadIdToDelete);
      const remainingChats = chats.filter((chat) => chat.thread_id !== threadIdToDelete);
      setChats(remainingChats);

      if (threadIdToDelete !== threadId) return;
      if (remainingChats.length > 0) {
        await selectChat(remainingChats[0].thread_id);
        return;
      }

      const chat = await createChat();
      setThreadId(chat.thread_id);
      setMessages([]);
      setChats([chat]);
      setError(null);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not delete this chat.");
    }
  }

  return (
    <main className="app-shell flex h-dvh overflow-hidden text-zinc-100">
      <ChatSidebar
        chats={chats}
        activeThreadId={threadId}
        isLoading={isLoading}
        activeView={view}
        isMobileOpen={isMobileSidebarOpen}
        onCloseMobile={() => setIsMobileSidebarOpen(false)}
        onNewChat={() => { setView("chat"); void startNewChat(); }}
        onSelectChat={(nextThreadId) => { setView("chat"); void selectChat(nextThreadId); }}
        onDeleteChat={removeChat}
        onOpenDocuments={() => setView("documents")}
      />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-white/[0.08] bg-zinc-950/65 px-4 backdrop-blur-xl sm:px-7">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="icon" onClick={() => setIsMobileSidebarOpen(true)} aria-label="Open chat history" className="md:hidden"><PanelLeftOpen size={19} /></Button>
            <div className="grid size-9 place-items-center rounded-xl bg-violet-500"><BrainCircuit size={20} /></div>
            <div><p className="text-sm font-semibold">{view === "documents" ? "Documents" : "CortexAI-Agent"}</p><p className="hidden text-xs text-zinc-500 sm:block">{view === "documents" ? "Indexing workspace" : "Private local workspace"}</p></div>
          </div>
          <div className="flex items-center gap-3"><span className="hidden items-center gap-2 text-xs text-zinc-500 sm:flex"><span className="size-2 rounded-full bg-emerald-400" /> Ready</span><Button variant="ghost" size="icon" onClick={() => setView(view === "chat" ? "documents" : "chat")} aria-label="Open documents"><Files size={18} /></Button><Button variant="ghost" size="icon" onClick={() => { setView("chat"); void startNewChat(); }} disabled={isLoading} aria-label="New chat"><SquarePen size={18} /></Button></div>
        </header>
        {view === "documents" ? <DocumentsPage /> : <>
          <ChatWindow messages={messages} />
          <section className="shrink-0 border-t border-white/[0.08] bg-zinc-950/85 px-4 py-4 backdrop-blur-xl sm:px-8 sm:py-5">
            <div className="mx-auto max-w-4xl">
              {error && <p role="alert" className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">{error}</p>}
              <ChatComposer
                value={input}
                isLoading={isLoading || !threadId}
                mode={chatMode}
                documents={availableDocuments}
                selectedDocumentIds={selectedDocumentIds}
                onChange={setInput}
                onModeChange={setChatMode}
                onSelectedDocumentIdsChange={setSelectedDocumentIds}
                onSend={sendMessage}
              />
            </div>
          </section>
        </>}
      </div>
    </main>
  );
}
