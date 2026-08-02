import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { ArrowUp, FileText, ListFilter, MessageCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { IndexedDocument } from "@/lib/api";

interface ChatComposerProps {
  value: string;
  isLoading: boolean;
  mode: "normal" | "documents";
  documents: IndexedDocument[];
  selectedDocumentIds: string[];
  onChange: (value: string) => void;
  onModeChange: (mode: "normal" | "documents") => void;
  onSelectedDocumentIdsChange: (documentIds: string[]) => void;
  onSend: () => void;
}

export function ChatComposer({ value, isLoading, mode, documents, selectedDocumentIds, onChange, onModeChange, onSelectedDocumentIdsChange, onSend }: ChatComposerProps) {
  const canSend = value.trim().length > 0 && !isLoading;
  const [isDocumentPickerOpen, setIsDocumentPickerOpen] = useState(false);
  const documentPickerRef = useRef<HTMLDivElement>(null);
  const allDocumentsSelected = selectedDocumentIds.length === 0;
  const selectionLabel = allDocumentsSelected ? "All docs" : `${selectedDocumentIds.length} doc${selectedDocumentIds.length === 1 ? "" : "s"}`;

  useEffect(() => {
    if (!isDocumentPickerOpen) return;

    function closeOnOutsideClick(event: PointerEvent) {
      if (!documentPickerRef.current?.contains(event.target as Node)) {
        setIsDocumentPickerOpen(false);
      }
    }

    document.addEventListener("pointerdown", closeOnOutsideClick);
    return () => document.removeEventListener("pointerdown", closeOnOutsideClick);
  }, [isDocumentPickerOpen]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canSend) onSend();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (canSend) onSend();
    }
  }

  function toggleDocument(documentId: string) {
    onSelectedDocumentIdsChange(
      selectedDocumentIds.includes(documentId)
        ? selectedDocumentIds.filter((id) => id !== documentId)
        : [...selectedDocumentIds, documentId],
    );
  }

  function setMode(nextMode: "normal" | "documents") {
    setIsDocumentPickerOpen(false);
    onModeChange(nextMode);
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <div className="relative">
        <Textarea value={value} onChange={(event) => onChange(event.target.value)} onKeyDown={handleKeyDown} placeholder="Message CortexAI-Agent..." aria-label="Chat message" disabled={isLoading} rows={1} className={`max-h-40 min-h-15 rounded-2xl border-white/[0.12] bg-zinc-900/90 py-4 leading-6 shadow-xl shadow-black/20 focus:border-violet-400 ${mode === "documents" ? "pr-28" : "pr-16"}`} />
        <div className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-1.5">
          {mode === "documents" && <div ref={documentPickerRef} className="relative">
            <button type="button" onClick={() => setIsDocumentPickerOpen((current) => !current)} aria-expanded={isDocumentPickerOpen} aria-label="Select documents for document chat" className={`flex h-10 items-center gap-1.5 rounded-xl border px-2.5 text-xs transition ${isDocumentPickerOpen ? "border-violet-300/60 bg-violet-500/25 text-violet-100" : "border-violet-400/20 bg-violet-500/10 text-violet-200 hover:bg-violet-500/20"}`}><ListFilter size={16} /><span className="hidden sm:inline">{selectionLabel}</span></button>
            {isDocumentPickerOpen && <div style={{ bottom: "calc(100% + 0.75rem)", width: "min(18rem, calc(100vw - 2rem))" }} className="absolute right-0 z-30 overflow-hidden rounded-2xl border border-white/[0.12] bg-zinc-900 p-2 shadow-2xl shadow-black/60">
              <div className="mb-2 border-b border-white/[0.08] px-2 pb-2"><p className="text-xs font-medium text-zinc-200">Select documents</p><p className="mt-0.5 text-[11px] text-zinc-500">Choose PDFs for this message only.</p></div>
              <button type="button" onClick={() => onSelectedDocumentIdsChange([])} className={`mb-1 flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition ${allDocumentsSelected ? "bg-violet-500/20 text-violet-100" : "text-zinc-400 hover:bg-white/[0.06]"}`}><span>All available documents</span><span className="text-zinc-500">{documents.length}</span></button>
              {documents.length === 0 ? <p className="px-2 py-3 text-xs text-zinc-500">No completed documents are available.</p> : <div className="max-h-56 space-y-1 overflow-y-auto">{documents.map((document) => <label key={document.id} className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-zinc-300 hover:bg-white/[0.06]"><input type="checkbox" checked={selectedDocumentIds.includes(document.id)} onChange={() => toggleDocument(document.id)} className="size-3.5 accent-violet-500" /><FileText size={14} className="shrink-0 text-violet-300" /><span className="truncate">{document.original_filename}</span></label>)}</div>}
            </div>}
          </div>}
          <Button type="submit" size="icon" className="size-10 rounded-xl shadow-lg shadow-violet-950/40" disabled={!canSend} aria-label="Send message"><ArrowUp size={18} /></Button>
        </div>
      </div>
      <div className="flex items-center justify-between gap-3 px-1 text-xs text-zinc-500">
        <div className="inline-flex rounded-lg border border-white/[0.08] bg-zinc-900 p-0.5"><button type="button" onClick={() => setMode("normal")} className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 transition ${mode === "normal" ? "bg-white/[0.1] text-zinc-100" : "hover:text-zinc-300"}`}><MessageCircle size={12} /> Chat</button><button type="button" onClick={() => setMode("documents")} className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 transition ${mode === "documents" ? "bg-violet-500/20 text-violet-200" : "hover:text-zinc-300"}`}><FileText size={12} /> Documents</button></div>
        <p>Enter to send. Shift + Enter for a new line.</p>
      </div>
    </form>
  );
}
