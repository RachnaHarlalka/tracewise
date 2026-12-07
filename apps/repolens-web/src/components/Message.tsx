import type { ChatMessage } from "@/lib/types";
import { Spinner } from "./Spinner";

/** Renders `inline code` spans; everything else stays plain text (React escapes it). */
function withCode(text: string) {
  return text.split(/(`[^`\n]+`)/g).map((part, i) =>
    part.startsWith("`") && part.endsWith("`") && part.length > 2 ? (
      <code key={i} className="rounded border border-line bg-panel2 px-1.5 py-px font-mono text-[12.5px]">
        {part.slice(1, -1)}
      </code>
    ) : (
      part
    ),
  );
}

export function Message({ msg }: { msg: ChatMessage }) {
  if (msg.role === "user") {
    return (
      <div className="max-w-[820px] self-end whitespace-pre-wrap rounded-2xl rounded-br-sm border border-accent/30 bg-accent/15 px-3.5 py-2.5 [overflow-wrap:anywhere]">
        {msg.text}
      </div>
    );
  }

  const bubble = "max-w-[820px] self-start rounded-2xl rounded-bl-sm border bg-panel px-4 py-3";

  if (msg.status === "pending") {
    return (
      <div className={`${bubble} border-line text-muted`}>
        <Spinner />
        Thinking…
      </div>
    );
  }

  if (msg.status === "error") {
    return <div className={`${bubble} border-bad/40 text-bad`}>{msg.error}</div>;
  }

  return (
    <div className={`${bubble} border-line`}>
      <div className="whitespace-pre-wrap [overflow-wrap:anywhere]">{withCode(msg.text)}</div>
      {msg.sources.length > 0 && (
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {msg.sources.map((s) => (
            <span key={s} className="rounded-full border border-accent/30 bg-accent/15 px-2 py-0.5 font-mono text-[11.5px] text-accent-text">
              {s}
            </span>
          ))}
        </div>
      )}
      <div className="mt-2 font-mono text-[11.5px] text-dim">
        {msg.promptTokens ?? "?"} in · {msg.outputTokens ?? "?"} out tokens · {msg.seconds.toFixed(1)}s
      </div>
    </div>
  );
}
