import { Check, Copy } from "lucide-react";
import { useState } from "react";

interface TextBlock {
  type: "text";
  value: string;
}

interface CodeBlockData {
  type: "code";
  language: string;
  value: string;
}

type ContentBlock = TextBlock | CodeBlockData;

interface MessageContentProps {
  content: string;
}

const CODE_FENCE_PATTERN = /```([^\r\n`]*)\r?\n([\s\S]*?)(?:```|$)/g;

function parseContent(content: string): ContentBlock[] {
  const blocks: ContentBlock[] = [];
  let previousEnd = 0;

  for (const match of content.matchAll(CODE_FENCE_PATTERN)) {
    const matchStart = match.index ?? 0;
    if (matchStart > previousEnd) blocks.push({ type: "text", value: content.slice(previousEnd, matchStart) });
    blocks.push({ type: "code", language: match[1].trim() || "code", value: match[2] });
    previousEnd = matchStart + match[0].length;
  }

  if (previousEnd < content.length) blocks.push({ type: "text", value: content.slice(previousEnd) });
  return blocks.length > 0 ? blocks : [{ type: "text", value: content }];
}

function CodeBlock({ language, value }: CodeBlockData) {
  const [isCopied, setIsCopied] = useState(false);

  async function copyCode() {
    try {
      await navigator.clipboard.writeText(value);
      setIsCopied(true);
      window.setTimeout(() => setIsCopied(false), 1_800);
    } catch {
      setIsCopied(false);
    }
  }

  return (
    <section className="my-3 overflow-hidden rounded-xl border border-white/[0.1] bg-[#0d0d0f] shadow-inner shadow-black/30">
      <header className="flex h-10 items-center justify-between border-b border-white/[0.08] bg-white/[0.035] px-3">
        <span className="font-mono text-xs font-medium lowercase text-zinc-400">{language}</span>
        <button
          type="button"
          onClick={() => void copyCode()}
          className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-zinc-400 transition hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-400"
          aria-label="Copy code"
        >
          {isCopied ? <Check size={14} className="text-emerald-400" /> : <Copy size={14} />}
          {isCopied ? "Copied" : "Copy code"}
        </button>
      </header>
      <pre className="overflow-x-auto p-4 font-mono text-[13px] leading-6 text-zinc-200"><code>{value}</code></pre>
    </section>
  );
}

export function MessageContent({ content }: MessageContentProps) {
  return (
    <div className="space-y-2">
      {parseContent(content).map((block, index) => (
        block.type === "code"
          ? <CodeBlock key={`code-${index}`} {...block} />
          : block.value && <span key={`text-${index}`} className="block whitespace-pre-wrap">{block.value}</span>
      ))}
    </div>
  );
}
