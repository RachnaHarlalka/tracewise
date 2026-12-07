import type { ChatRequest, ChatResponse, IndexRequest, IndexResponse } from "./types";

const API_URL = (process.env.NEXT_PUBLIC_REPOLENS_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** An HTTP error from the RepoLens API, with FastAPI's `detail` as the message. */
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function post<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, `Can't reach the RepoLens API at ${API_URL}. Is it running?`);
  }

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    // FastAPI sends {detail: "..."} for HTTPException and {detail: [{msg}, ...]} for validation errors.
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((e: { msg: string }) => e.msg).join("; ")
      : detail || res.statusText || "Request failed";
    throw new ApiError(res.status, message);
  }
  return data as T;
}

export const indexRepo = (req: IndexRequest) => post<IndexResponse>("/index", req);
export const chat = (req: ChatRequest) => post<ChatResponse>("/chat", req);

/** Split the "Sources: a, b" line that chat_turn appends into the answer and a list of paths. */
export function splitSources(answer: string): { text: string; sources: string[] } {
  const m = answer.match(/^([\s\S]*?)\n\nSources: (.+)$/);
  return m ? { text: m[1], sources: m[2].split(", ") } : { text: answer, sources: [] };
}
