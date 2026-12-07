"use client";

import { useState } from "react";
import { indexRepo } from "@/lib/api";
import type { SavedRepo } from "@/lib/types";
import { Spinner } from "./Spinner";

type Note = { kind: "info" | "ok" | "error"; text: string } | null;

export function IndexForm({ onIndexed }: { onIndexed: (repo: SavedRepo, reused: boolean) => void }) {
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim() || busy) return;
    setBusy(true);
    setNote({ kind: "info", text: "Indexing: downloading, chunking and embedding…" });
    try {
      const res = await indexRepo({ repo_url: url.trim(), branch: branch.trim() || null });
      onIndexed(
        { branchId: res.branch_id, owner: res.owner, repo: res.repo, branch: res.branch, totalChunks: res.total_chunks },
        res.reused,
      );
      setNote({ kind: "ok", text: res.reused ? "Already indexed. Reusing it." : `Ready: ${res.total_chunks} chunks.` });
    } catch (err) {
      setNote({ kind: "error", text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  const input =
    "w-full rounded-lg border border-line2 bg-panel2 px-3 py-2.5 font-mono text-[12.5px] outline-none " +
    "placeholder:text-dim focus:border-accent focus:ring-3 focus:ring-accent/15 disabled:opacity-60";

  return (
    <form onSubmit={submit} className="flex flex-col">
      <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-dim">Index a repo</h2>
      <label htmlFor="url" className="mb-1 text-xs text-muted">GitHub URL</label>
      <input id="url" className={input} placeholder="https://github.com/owner/repo" autoComplete="off"
        value={url} onChange={(e) => setUrl(e.target.value)} disabled={busy} />
      <label htmlFor="branch" className="mt-3 mb-1 text-xs text-muted">Branch (optional)</label>
      <input id="branch" className={input} placeholder="default branch" autoComplete="off"
        value={branch} onChange={(e) => setBranch(e.target.value)} disabled={busy} />
      <button type="submit" disabled={busy || !url.trim()}
        className="mt-3 rounded-lg bg-accent px-4 py-2.5 font-semibold text-white transition hover:brightness-110 disabled:cursor-default disabled:opacity-45">
        {busy ? "Indexing…" : "Index"}
      </button>
      <p role="status" className={"mt-2.5 min-h-5 text-[12.5px] " +
        (note?.kind === "error" ? "text-bad" : note?.kind === "ok" ? "text-ok" : "text-muted")}>
        {note?.kind === "info" && <Spinner />}
        {note?.text}
      </p>
    </form>
  );
}
