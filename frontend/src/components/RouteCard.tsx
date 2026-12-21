"use client";

import { AlertTriangle, CheckCircle2, Clock, Route as RouteIcon } from "lucide-react";
import { RISK_BADGE_CLASSES, RISK_COLORS, RISK_LABELS, ROUTE_COLORS, formatDuration, formatEta } from "@/lib/format";
import type { Checkpoint, RouteOption } from "@/types/routing";

function getPeakHazard(checkpoints: Checkpoint[]): Checkpoint | null {
  if (!checkpoints.length) return null;
  return checkpoints.reduce((worst, cp) => {
    if (cp.risk_score !== worst.risk_score) return cp.risk_score > worst.risk_score ? cp : worst;
    return cp.wind_mph > worst.wind_mph ? cp : worst;
  }, checkpoints[0]);
}

interface RouteCardProps {
  route: RouteOption;
  selected: boolean;
  onSelect: () => void;
}

export function RouteCard({ route, selected, onSelect }: RouteCardProps) {
  const s = route.summary;
  const total = Math.max(1, s.total_distance_miles);
  const routeColor = ROUTE_COLORS[route.index % ROUTE_COLORS.length];

  const segments = [
    { key: "low" as const, miles: s.low_miles },
    { key: "moderate" as const, miles: s.moderate_miles },
    { key: "high" as const, miles: s.high_miles },
    { key: "severe" as const, miles: s.severe_miles },
    { key: "no_travel" as const, miles: s.no_travel_miles },
  ].filter((seg) => seg.miles > 0);

  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full rounded-xl border p-3 text-left transition ${
        selected
          ? "border-sky-400/80 bg-slate-800/80 shadow-lg shadow-sky-950/30"
          : "border-slate-800 bg-slate-900/50 hover:border-slate-700 hover:bg-slate-800/40"
      }`}
    >
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: routeColor }} />
          <span className="text-sm font-semibold text-slate-100">{route.name}</span>
          {route.is_recommended && (
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-300">
              <CheckCircle2 className="h-3 w-3" /> Recommended
            </span>
          )}
        </div>
        <span className={`rounded-md border px-1.5 py-0.5 text-[10px] font-semibold ${RISK_BADGE_CLASSES[s.max_risk_level]}`}>
          Max: {RISK_LABELS[s.max_risk_level]}
        </span>
      </div>

      <div className="mb-2 flex items-center gap-3 text-xs text-slate-300">
        <span className="inline-flex items-center gap-1">
          <RouteIcon className="h-3.5 w-3.5 text-slate-400" />
          {s.total_distance_miles.toFixed(0)} mi
        </span>
        <span className="inline-flex items-center gap-1">
          <Clock className="h-3.5 w-3.5 text-slate-400" />
          {formatDuration(s.duration_minutes)}
        </span>
        <span className="text-slate-400">Avg risk: {s.avg_risk_score.toFixed(2)}</span>
      </div>

      {/* Stacked risk mileage bar */}
      <div className="mb-2 flex h-2 w-full overflow-hidden rounded-full bg-slate-800">
        {segments.map((seg) => (
          <div
            key={seg.key}
            title={`${RISK_LABELS[seg.key]}: ${seg.miles.toFixed(1)} mi`}
            style={{
              width: `${(seg.miles / total) * 100}%`,
              backgroundColor: RISK_COLORS[seg.key],
            }}
          />
        ))}
      </div>

      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-400">
        {s.no_travel_miles > 0 && <span className="text-rose-300">No Travel: {s.no_travel_miles.toFixed(0)} mi</span>}
        {s.severe_miles > 0 && <span className="text-red-300">Severe: {s.severe_miles.toFixed(0)} mi</span>}
        {s.high_miles > 0 && <span className="text-orange-300">High: {s.high_miles.toFixed(0)} mi</span>}
        {s.moderate_miles > 0 && <span className="text-amber-300">Mod: {s.moderate_miles.toFixed(0)} mi</span>}
        <span>Low: {s.low_miles.toFixed(0)} mi</span>
      </div>

      {(() => {
        const peak = getPeakHazard(route.checkpoints);
        if (!peak) return null;
        return (
          <div className="mt-1.5 flex items-center justify-between gap-2 rounded-md border border-slate-800/90 bg-slate-950/60 px-2 py-1 text-[10px] text-slate-300">
            <span className="truncate">
              Peak: <strong>Mi {peak.distance_miles.toFixed(0)}</strong> · Wind {peak.wind_mph.toFixed(0)} mph
              {peak.snow_in_hr > 0 ? ` · Snow ${peak.snow_in_hr.toFixed(2)} in/h` : ""}
              {peak.rain_in_hr > 0 ? ` · Rain ${peak.rain_in_hr.toFixed(2)} in/h` : ""}
            </span>
            <span className="shrink-0 text-slate-400">{formatEta(peak.eta)}</span>
          </div>
        );
      })()}

      {s.load_overrides_count > 0 && (
        <div className="mt-1.5 inline-flex items-center gap-1 rounded bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
          <AlertTriangle className="h-3 w-3" />
          {s.load_overrides_count} checkpoint{s.load_overrides_count > 1 ? "s" : ""} upgraded by load weight
        </div>
      )}
    </button>
  );
}
