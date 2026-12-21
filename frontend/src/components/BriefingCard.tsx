"use client";

import { Sparkles, ShieldCheck } from "lucide-react";

interface BriefingCardProps {
  text: string;
  source: string;
}

export function BriefingCard({ text, source }: BriefingCardProps) {
  if (!text) return null;
  const isGemini = source === "gemini";

  return (
    <div className="rounded-xl border border-slate-700/70 bg-gradient-to-br from-slate-900 to-slate-800/70 p-3">
      <div className="mb-1 flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-sky-300">
          {isGemini ? <Sparkles className="h-3.5 w-3.5" /> : <ShieldCheck className="h-3.5 w-3.5" />}
          Dispatch Briefing
        </span>
        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
          {isGemini ? "Gemini AI" : "Rule Summary"}
        </span>
      </div>
      <p className="text-xs leading-relaxed text-slate-200">{text}</p>
    </div>
  );
}
