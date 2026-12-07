"use client";

import { repoLabel } from "@/lib/storage";
import type { SavedRepo } from "@/lib/types";

type Props = {
  repos: SavedRepo[];
  selectedId: number | null;
  onSelect: (repo: SavedRepo) => void;
  onRemove: (repo: SavedRepo) => void;
};

export function RepoList({ repos, selectedId, onSelect, onRemove }: Props) {
  return (
    <section>
      <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-dim">Indexed repos</h2>
      {repos.length === 0 ? (
        <p className="text-[12.5px] text-dim">None yet.</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {repos.map((r) => (
            <li key={r.branchId} className="group relative">
              <button
                onClick={() => onSelect(r)}
                className={
                  "flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left font-mono text-[12.5px] transition " +
                  (r.branchId === selectedId ? "border-accent/35 bg-accent/15" : "border-transparent hover:bg-panel2")
                }
              >
                <span className="truncate">{repoLabel(r)}</span>
                <span className="shrink-0 text-muted group-hover:invisible">{r.totalChunks ?? "–"} chunks</span>
              </button>
              <button
                onClick={() => onRemove(r)}
                aria-label={`Remove ${repoLabel(r)} from the list`}
                className="invisible absolute top-1/2 right-2 -translate-y-1/2 rounded px-1.5 text-xs text-muted hover:text-bad group-hover:visible"
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
