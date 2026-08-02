import { useEffect, useRef } from "react";
import { Bot } from "lucide-react";

import { MessageBubble } from "@/components/chat/message-bubble";
import type { ChatMessage } from "@/types/chat";

interface ChatWindowProps { messages: ChatMessage[]; }

export function ChatWindow({ messages }: ChatWindowProps) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  if (messages.length === 0) {
    return (
      <div className="grid min-h-0 flex-1 place-items-center px-4 text-center">
        <div className="max-w-sm rounded-3xl border border-white/[0.08] bg-zinc-900/60 px-8 py-9 shadow-2xl shadow-black/20">
          <div className="mx-auto mb-5 grid size-14 place-items-center rounded-2xl bg-violet-500 shadow-lg shadow-violet-500/25"><Bot size={24} /></div>
          <h2 className="text-xl font-semibold tracking-tight">Start a new conversation</h2>
          <p className="mt-2 text-sm leading-6 text-zinc-400">Ask CortexAI-Agent anything. Your messages are saved in this chat.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 py-7 sm:px-8 sm:py-9">
      <div className="mx-auto flex max-w-4xl flex-col gap-5 sm:gap-6">
        {messages.map((message) => <MessageBubble key={message.id} message={message} />)}
        <div ref={endRef} />
      </div>
    </div>
  );
}
