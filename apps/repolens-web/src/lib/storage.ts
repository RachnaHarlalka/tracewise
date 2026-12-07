import { useSyncExternalStore } from "react";
import type { SavedRepo } from "./types";

// The list of indexed repos lives in localStorage, an external store that React reads with
// useSyncExternalStore. It exists only in the browser; the server render sees an empty list.

const KEY = "repolens.repos";
const EMPTY: SavedRepo[] = [];
const listeners = new Set<() => void>();
let cache: { raw: string | null; repos: SavedRepo[] } = { raw: null, repos: EMPTY };

function read(): SavedRepo[] {
  const raw = localStorage.getItem(KEY);
  if (raw !== cache.raw) {
    // Parse only when the stored text changed, so React gets the same array between renders.
    let repos = EMPTY;
    try {
      const parsed = JSON.parse(raw ?? "[]");
      if (Array.isArray(parsed)) repos = parsed;
    } catch {}
    cache = { raw, repos };
  }
  return cache.repos;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener); // changes made in other tabs
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export function useSavedRepos(): SavedRepo[] {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}

export function saveRepos(repos: SavedRepo[]) {
  localStorage.setItem(KEY, JSON.stringify(repos));
  listeners.forEach((l) => l());
}

export const repoLabel = (r: SavedRepo) => `${r.owner}/${r.repo}@${r.branch}`;
