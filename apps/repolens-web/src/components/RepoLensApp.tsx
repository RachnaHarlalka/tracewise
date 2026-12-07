"use client";

import { useState } from "react";
import { repoLabel, saveRepos, useSavedRepos } from "@/lib/storage";
import type { SavedRepo } from "@/lib/types";
import { ChatPanel } from "./ChatPanel";
import { IndexForm } from "./IndexForm";
import { RepoList } from "./RepoList";

export function RepoLensApp() {
  const repos = useSavedRepos();
  const [selected, setSelected] = useState<SavedRepo | null>(null);
  const [conversation, setConversation] = useState(0); // bump to remount ChatPanel = new conversation

  function select(repo: SavedRepo) {
    setSelected(repo);
    setConversation((c) => c + 1);
  }

  function onIndexed(repo: SavedRepo) {
    const old = repos.find((r) => r.branchId === repo.branchId);
    const entry = { ...repo, totalChunks: repo.totalChunks ?? old?.totalChunks ?? null }; // a reused index returns no count
    saveRepos([entry, ...repos.filter((r) => r.branchId !== repo.branchId)]);
    select(entry);
  }

  function remove(repo: SavedRepo) {
    saveRepos(repos.filter((r) => r.branchId !== repo.branchId));
    if (selected?.branchId === repo.branchId) setSelected(null);
  }

  return (
    <div className="grid h-dvh grid-cols-[320px_minmax(0,1fr)]">
      <aside className="flex flex-col gap-6 overflow-y-auto border-r border-line bg-panel px-4.5 py-5.5">
        <div className="flex items-center gap-2.5">
          <div className="grid size-7.5 place-items-center rounded-lg bg-linear-to-br from-[#3d78ff] to-[#6a3dff] font-bold">R</div>
          <div>
            <b className="text-base">RepoLens</b>
            <small className="-mt-0.5 block text-[11.5px] text-muted">Chat with any public GitHub repo</small>
          </div>
        </div>
        <IndexForm onIndexed={onIndexed} />
        <RepoList repos={repos} selectedId={selected?.branchId ?? null} onSelect={select} onRemove={remove} />
      </aside>

      <main className="flex min-w-0 flex-col">
        <header className="flex items-center gap-3 border-b border-line px-6 py-4">
          <h1 className={"flex-1 truncate text-sm " + (selected ? "font-mono font-semibold" : "text-muted")}>
            {selected ? repoLabel(selected) : "No repo selected"}
          </h1>
          <button
            onClick={() => setConversation((c) => c + 1)}
            disabled={!selected}
            className="rounded-lg border border-line2 px-2.5 py-1 text-xs text-muted transition hover:text-foreground disabled:opacity-40"
          >
            New conversation
          </button>
        </header>
        <ChatPanel key={`${selected?.branchId ?? "none"}-${conversation}`} repo={selected} />
      </main>
    </div>
  );
}
