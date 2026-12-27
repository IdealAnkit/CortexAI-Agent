import { Files, MessageSquareText, PanelLeftClose, Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { ConversationSummary } from "@/lib/api";

interface ChatSidebarProps {
  chats: ConversationSummary[];
  activeThreadId: string;
  isLoading: boolean;
  onNewChat: () => void;
  onSelectChat: (threadId: string) => void;
  onDeleteChat: (threadId: string) => void;
  activeView: "chat" | "documents";
  onOpenDocuments: () => void;
  isMobileOpen: boolean;
  onCloseMobile: () => void;
}

export function ChatSidebar({ chats, activeThreadId, isLoading, onNewChat, onSelectChat, onDeleteChat, activeView, onOpenDocuments, isMobileOpen, onCloseMobile }: ChatSidebarProps) {
  function handleNewChat() {
    onCloseMobile();
    onNewChat();
  }

  function handleSelectChat(threadId: string) {
    onCloseMobile();
    onSelectChat(threadId);
  }

  function handleOpenDocuments() {
    onCloseMobile();
    onOpenDocuments();
  }

  return (
    <>
      {isMobileOpen && <button type="button" aria-label="Close chat history" onClick={onCloseMobile} className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm md:hidden" />}
      <aside className={cn("fixed inset-y-0 left-0 z-50 flex w-72 max-w-[86vw] flex-col border-r border-white/[0.08] bg-zinc-950 p-3 shadow-2xl shadow-black/50 transition-transform duration-200 md:static md:z-auto md:w-64 md:max-w-none md:shrink-0 md:translate-x-0 md:bg-zinc-950/90 md:shadow-none", isMobileOpen ? "translate-x-0" : "-translate-x-full")}>
        <div className="mb-6 flex items-center justify-between gap-3 px-2 pt-2">
          <div className="flex items-center gap-3"><div className="grid size-10 place-items-center rounded-xl bg-violet-500 shadow-lg shadow-violet-950/30"><MessageSquareText size={20} /></div><div><h1 className="font-semibold tracking-tight">CortexAI-Agent</h1><p className="text-xs text-zinc-500">Your chats</p></div></div>
          <Button variant="ghost" size="icon" onClick={onCloseMobile} aria-label="Close chat history" className="md:hidden"><PanelLeftClose size={19} /></Button>
        </div>
        <Button onClick={handleNewChat} disabled={isLoading} className="mb-5 h-11 gap-2 rounded-xl shadow-lg shadow-violet-950/30"><Plus size={17} /> New chat</Button>
        <button type="button" onClick={handleOpenDocuments} className={cn("mb-5 flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-sm transition", activeView === "documents" ? "bg-violet-500/15 text-violet-200" : "text-zinc-400 hover:bg-white/[0.05] hover:text-white")}><Files size={17} /> Documents</button>
        <p className="mb-2 px-2 text-[11px] font-medium uppercase tracking-[0.16em] text-zinc-500">Recent chats</p>
        <nav className="min-h-0 flex-1 space-y-1 overflow-y-auto" aria-label="Saved chats">
          {chats.map((chat) => (
            <div key={chat.thread_id} className={cn("group flex items-center rounded-xl", activeThreadId === chat.thread_id ? "bg-white/[0.09]" : "hover:bg-white/[0.05]")}>
              <button type="button" onClick={() => handleSelectChat(chat.thread_id)} className={cn("flex min-w-0 flex-1 items-center gap-2 px-3 py-2.5 text-left text-sm text-zinc-400 transition-colors hover:text-white", activeThreadId === chat.thread_id && "text-white")}>
                <MessageSquareText size={15} className="shrink-0" />
                <span className="truncate">{chat.title}</span>
              </button>
              <button type="button" onClick={() => onDeleteChat(chat.thread_id)} disabled={isLoading} aria-label={`Delete ${chat.title}`} className="mr-1 grid size-8 shrink-0 place-items-center rounded-md text-zinc-500 opacity-100 transition hover:bg-red-500/15 hover:text-red-300 disabled:pointer-events-none md:opacity-0 md:group-hover:opacity-100 md:focus-visible:opacity-100"><Trash2 size={15} /></button>
            </div>
          ))}
        </nav>
        <p className="border-t border-white/[0.08] px-2 pt-4 text-xs leading-5 text-zinc-600">Only this browser can see your chats. Please do not share private details.</p>
      </aside>
    </>
  );
}
