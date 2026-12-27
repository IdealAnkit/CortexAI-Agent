import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, FileText, FolderOpen, Layers3, Trash2, UploadCloud, XCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { deleteDocument, getDocumentChunks, listDocuments, type DocumentChunk, type IndexedDocument, uploadPdf } from "@/lib/api";

const MAX_FILE_SIZE = 4 * 1024 * 1024;

function formatFileSize(size: number): string {
  return `${(size / 1024 / 1024).toFixed(size < 1024 * 1024 ? 1 : 2)} MB`;
}

function formatDate(date: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(date));
}

function StatusBadge({ status }: { status: IndexedDocument["status"] }) {
  const styles = {
    completed: "bg-emerald-400/10 text-emerald-300",
    processing: "bg-amber-400/10 text-amber-300",
    failed: "bg-red-400/10 text-red-300",
  };
  return <span className={`rounded-full px-2.5 py-1 text-xs font-medium capitalize ${styles[status]}`}>{status}</span>;
}

export function DocumentsPage() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [documents, setDocuments] = useState<IndexedDocument[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [expandedDocumentId, setExpandedDocumentId] = useState<string | null>(null);
  const [chunksByDocument, setChunksByDocument] = useState<Record<string, DocumentChunk[]>>({});
  const [loadingChunksId, setLoadingChunksId] = useState<string | null>(null);

  useEffect(() => { void refreshDocuments(); }, []);

  async function refreshDocuments() {
    try {
      setDocuments(await listDocuments());
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load documents.");
    }
  }

  async function indexFile(file: File | undefined) {
    if (!file || isUploading) return;
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setError("Please choose a PDF file.");
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      setError("The PDF exceeds the 4 MB upload limit.");
      return;
    }

    setError(null);
    setNotice(null);
    setProgress(0);
    setIsUploading(true);
    try {
      const result = await uploadPdf(file, setProgress);
      setNotice(`${file.name} indexed: ${result.pages} pages and ${result.chunks} chunks.`);
      await refreshDocuments();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Document indexing failed.");
    } finally {
      setIsUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    void indexFile(event.target.files?.[0]);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    void indexFile(event.dataTransfer.files[0]);
  }

  async function removeDocument(document: IndexedDocument) {
    if (!window.confirm(`Delete ${document.original_filename} and its indexed vectors?`)) return;
    try {
      await deleteDocument(document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      setExpandedDocumentId((current) => current === document.id ? null : current);
      setNotice(`${document.original_filename} was deleted.`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not delete the document.");
    }
  }

  async function toggleChunks(document: IndexedDocument) {
    if (expandedDocumentId === document.id) {
      setExpandedDocumentId(null);
      return;
    }

    setExpandedDocumentId(document.id);
    if (chunksByDocument[document.id]) return;

    setLoadingChunksId(document.id);
    try {
      const chunks = await getDocumentChunks(document.id);
      setChunksByDocument((current) => ({ ...current, [document.id]: chunks }));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load document chunks.");
      setExpandedDocumentId(null);
    } finally {
      setLoadingChunksId(null);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 py-7 sm:px-8 sm:py-9">
      <div className="mx-auto max-w-5xl space-y-8">
        <div>
          <p className="text-sm font-medium text-violet-300">Knowledge base</p>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">Documents</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-zinc-400">Upload PDFs to extract pages, create chunks, generate embeddings, and persist them for future RAG retrieval.</p>
        </div>

        <div onDragOver={(event) => { event.preventDefault(); setIsDragging(true); }} onDragLeave={() => setIsDragging(false)} onDrop={handleDrop} className={`rounded-3xl border border-dashed p-8 text-center transition sm:p-12 ${isDragging ? "border-violet-400 bg-violet-500/10" : "border-white/[0.14] bg-zinc-900/65"}`}>
          <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-violet-500/15 text-violet-300"><UploadCloud size={28} /></div>
          <h3 className="mt-4 font-semibold">Upload a PDF</h3>
          <p className="mt-2 text-sm text-zinc-400">Drag and drop it here, or browse from your computer. Maximum 4 MB and about 20 full pages. This is a public demo, so please do not upload private files.</p>
          <input ref={inputRef} type="file" accept="application/pdf,.pdf" onChange={handleFileChange} className="hidden" />
          <Button type="button" onClick={() => inputRef.current?.click()} disabled={isUploading} className="mt-5 gap-2 rounded-xl"><FolderOpen size={17} /> Browse PDF</Button>
          {isUploading && <div className="mx-auto mt-6 max-w-sm text-left"><div className="mb-2 flex justify-between text-xs text-zinc-400"><span>Uploading and indexing...</span><span>{progress}%</span></div><div className="h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-violet-500 transition-all" style={{ width: `${progress}%` }} /></div></div>}
        </div>

        {error && <p role="alert" className="flex items-center gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-200"><XCircle size={17} /> {error}</p>}
        {notice && <p className="flex items-center gap-2 rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200"><CheckCircle2 size={17} /> {notice}</p>}

        <section>
          <div className="mb-4 flex items-center justify-between"><h3 className="text-lg font-semibold">Indexed documents</h3><span className="text-sm text-zinc-500">{documents.length} total</span></div>
          {documents.length === 0 ? <div className="rounded-2xl border border-white/[0.08] bg-zinc-900/45 px-6 py-12 text-center text-sm text-zinc-500"><FileText className="mx-auto mb-3" size={25} />No documents indexed yet.</div> : <div className="overflow-hidden rounded-2xl border border-white/[0.08] bg-zinc-900/55">
            {documents.map((document) => {
              const isExpanded = expandedDocumentId === document.id;
              const chunks = chunksByDocument[document.id];
              return <article key={document.id} className="border-b border-white/[0.07] last:border-b-0">
                <div className="flex items-center gap-4 px-4 py-4 sm:px-5">
                  <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-red-500/10 text-red-300"><FileText size={19} /></div>
                  <div className="min-w-0 flex-1"><h4 className="truncate text-sm font-medium">{document.original_filename}</h4><p className="mt-1 text-xs text-zinc-500">{document.total_pages} pages · {document.total_chunks} chunks · {formatFileSize(document.size)} · {formatDate(document.upload_time)}</p>{document.error_message && <p className="mt-1 text-xs text-red-300">{document.error_message}</p>}</div>
                  <StatusBadge status={document.status} />
                  <button type="button" onClick={() => void toggleChunks(document)} disabled={document.status !== "completed"} aria-expanded={isExpanded} className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg px-2 text-xs text-zinc-400 transition hover:bg-violet-500/15 hover:text-violet-200 disabled:cursor-not-allowed disabled:opacity-40"><Layers3 size={16} /><span className="hidden sm:inline">Chunks</span>{isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}</button>
                  <button type="button" onClick={() => void removeDocument(document)} aria-label={`Delete ${document.original_filename}`} className="grid size-9 shrink-0 place-items-center rounded-lg text-zinc-500 transition hover:bg-red-500/15 hover:text-red-300"><Trash2 size={17} /></button>
                </div>
                {isExpanded && <div className="border-t border-white/[0.07] bg-black/15 px-4 py-4 sm:px-5">
                  <dl className="grid gap-3 text-xs sm:grid-cols-4"><div><dt className="text-zinc-500">Pages</dt><dd className="mt-1 font-medium text-zinc-200">{document.total_pages}</dd></div><div><dt className="text-zinc-500">Chunks</dt><dd className="mt-1 font-medium text-zinc-200">{document.total_chunks}</dd></div><div><dt className="text-zinc-500">File size</dt><dd className="mt-1 font-medium text-zinc-200">{formatFileSize(document.size)}</dd></div><div><dt className="text-zinc-500">Document ID</dt><dd className="mt-1 truncate font-mono text-zinc-300" title={document.id}>{document.id}</dd></div></dl>
                  <div className="mt-5"><div className="mb-2 flex items-center justify-between"><h5 className="text-sm font-medium">All chunks</h5><span className="text-xs text-zinc-500">{chunks?.length ?? document.total_chunks} total</span></div>{loadingChunksId === document.id ? <p className="text-sm text-zinc-400">Loading chunks...</p> : chunks?.length ? <div className="space-y-2">{chunks.map((chunk) => <details key={chunk.id} className="rounded-xl border border-white/[0.08] bg-zinc-950/45"><summary className="cursor-pointer px-3 py-2 text-sm text-zinc-200">Chunk {chunk.index + 1}{chunk.page ? ` · Page ${chunk.page}` : ""}<span className="ml-2 text-xs text-zinc-500">{chunk.character_count} characters</span></summary><p className="max-h-64 overflow-y-auto whitespace-pre-wrap border-t border-white/[0.07] px-3 py-3 text-xs leading-5 text-zinc-400">{chunk.text}</p></details>)}</div> : <p className="text-sm text-zinc-500">No chunks were stored for this document.</p>}</div>
                </div>}
              </article>;
            })}
          </div>}
        </section>
      </div>
    </div>
  );
}
