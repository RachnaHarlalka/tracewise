"use client";

import { useEffect, useRef, useState } from "react";
import { chat, splitSources } from "@/lib/api";
import { repoLabel } from "@/lib/storage";
import type { ChatMessage, SavedRepo } from "@/lib/types";
import { Message } from "./Message";

/** One conversation with one indexed branch. Remount it (change `key`) to start a new conversation. */
export function ChatPanel({ repo }: { repo: SavedRepo | null }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (repo) inputRef.current?.focus();
  }, [repo]);

  async function ask() {
    const q = question.trim();
    if (!q || !repo || busy) return;
    const pendingId = crypto.randomUUID();
    setBusy(true);
    setQuestion("");
    setMessages((m) => [...m, { id: crypto.randomUUID(), role: "user", text: q }, { id: pendingId, role: "assistant", status: "pending" }]);

    const started = performance.now();
    let reply: ChatMessage;
    try {
      const res = await chat({ branch_id: repo.branchId, question: q, session_id: sessionId });
      setSessionId(res.session_id);
      const { text, sources } = splitSources(res.answer);
      reply = {
        id: pendingId, role: "assistant", status: "done", text, sources,
        promptTokens: res.prompt_tokens, outputTokens: res.output_tokens,
        seconds: (performance.now() - started) / 1000,
      };
    } catch (err) {
      reply = { id: pendingId, role: "assistant", status: "error", error: (err as Error).message };
    }
    setMessages((m) => m.map((x) => (x.id === pendingId ? reply : x)));
    setBusy(false);
    inputRef.current?.focus();
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={listRef} className="flex flex-1 flex-col gap-4 overflow-y-auto px-6 py-6">
        {messages.length === 0 ? (
          <div className="m-auto max-w-md text-center text-muted">
            <b className="mb-1.5 block text-base text-foreground">{repo ? repoLabel(repo) : "Index a repo to start"}</b>
            {repo
              ? "Ask anything about this repo. Answers cite the files they came from."
              : "Paste a public GitHub URL on the left. Indexing downloads, chunks and embeds the repo; it can take a minute."}
          </div>
        ) : (
          messages.map((m) => <Message key={m.id} msg={m} />)
        )}
      </div>

      <form
        onSubmit={(e) => { e.preventDefault(); ask(); }}
        className="flex gap-2.5 border-t border-line px-6 py-3.5"
      >
        <textarea
          ref={inputRef}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } }}
          disabled={!repo}
          placeholder={repo ? "Ask about the repo…  (Enter to send, Shift+Enter for a new line)" : "Select or index a repo first"}
          className="h-12 flex-1 resize-none rounded-lg border border-line2 bg-panel2 px-3 py-2.5 outline-none placeholder:text-dim focus:border-accent focus:ring-3 focus:ring-accent/15 disabled:opacity-50"
        />
        <button type="submit" disabled={!repo || busy || !question.trim()}
          className="rounded-lg bg-accent px-5 font-semibold text-white transition hover:brightness-110 disabled:cursor-default disabled:opacity-45">
          Ask
        </button>
      </form>
    </div>
  );
}
