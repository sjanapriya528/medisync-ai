import { useState } from "react";
import { Sparkles, Send } from "lucide-react";
import { api } from "../api/client";
import type { AIResponse } from "../api/types";

interface Props {
  module: "stockouts" | "expiry" | "redistribution" | "procurement" | "executive_brief";
  facilityId?: string;
}

export function AIExplainerPanel({ module, facilityId }: Props) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AIResponse | null>(null);

  const handleAsk = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res =
        module === "executive_brief"
          ? await api.aiExecutiveBrief({
              facility_id: facilityId || undefined,
              user_question: question.trim() || undefined,
            })
          : await api.aiExplain({
              module,
              facility_id: facilityId || undefined,
              user_question: question.trim() || undefined,
            });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate AI explanation");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="rounded-2xl border border-lavender/50 bg-lilac p-5 text-navy shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-navy text-ivory">
            <Sparkles className="h-4 w-4 text-lavender" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-navy">AI Decision Intelligence (Read-Only)</h3>
            <p className="text-xs text-slate">
              Grounded strictly in pre-computed deterministic metrics; cannot modify stock.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => handleAsk()}
          disabled={loading}
          className="rounded-lg bg-navy px-3.5 py-1.5 text-xs font-medium text-ivory transition hover:opacity-90 disabled:opacity-50"
        >
          {loading ? "Analyzing..." : "Generate Grounded Brief"}
        </button>
      </div>

      <form onSubmit={handleAsk} className="mt-3 flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask why (e.g., Why wasn't another facility selected?)"
          className="flex-1 rounded-lg border border-lavender/60 bg-ivory px-3 py-1.5 text-sm text-navy placeholder:text-slate focus:border-navy focus:outline-none"
        />
        <button
          type="submit"
          disabled={loading}
          aria-label="Ask AI"
          className="inline-flex items-center gap-1 rounded-lg bg-lavender px-3 py-1.5 text-xs font-semibold text-navy hover:opacity-90 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
          Ask
        </button>
      </form>

      {error && (
        <div className="mt-3 rounded-lg border border-coral bg-coral/20 px-3 py-2 text-xs text-navy">
          {error}
        </div>
      )}

      {result && (
        <div className="mt-4 space-y-3 rounded-xl border border-lavender/40 bg-ivory p-4">
          <div className="flex items-center justify-between text-xs text-slate">
            <span>
              Source: <strong className="text-navy">{result.source}</strong> ({result.model})
            </span>
          </div>
          <p className="text-sm font-medium text-navy">{result.summary}</p>
          {result.key_findings.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate">Key Findings</h4>
              <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-navy">
                {result.key_findings.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
          )}
          {result.recommended_actions.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-slate">Recommended Actions</h4>
              <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-navy">
                {result.recommended_actions.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
