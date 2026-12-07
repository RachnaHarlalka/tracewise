// Mirrors apps/repolens/src/repolens/schemas.py. Keep the two in sync.

export type IndexRequest = {
  repo_url: string;
  branch: string | null; // null: branch in the URL, else the repo's default branch
};

export type IndexResponse = {
  branch_id: number;
  owner: string;
  repo: string;
  branch: string;
  status: string;
  total_chunks: number | null; // null when an existing index was reused
  reused: boolean;
};

export type ChatRequest = {
  branch_id: number;
  question: string;
  session_id: string | null; // null starts a new conversation
};

export type ChatResponse = {
  answer: string; // ends with "\n\nSources: a, b" when sources were used
  session_id: string;
  prompt_tokens: number | null;
  output_tokens: number | null;
};

/** An indexed branch the user can chat with (remembered in the browser). */
export type SavedRepo = {
  branchId: number;
  owner: string;
  repo: string;
  branch: string;
  totalChunks: number | null;
};

export type ChatMessage =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "assistant"; status: "pending" }
  | {
      id: string;
      role: "assistant";
      status: "done";
      text: string;
      sources: string[];
      promptTokens: number | null;
      outputTokens: number | null;
      seconds: number;
    }
  | { id: string; role: "assistant"; status: "error"; error: string };
