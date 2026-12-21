"use client";

import { useEffect } from "react";
import { CloudRain, Pause, Play, Snowflake, Wind, ShieldAlert, Eye, EyeOff } from "lucide-react";
import type { HeatmapMetric } from "@/types/routing";

interface ForecastSliderProps {
  hourOffset: number;
  maxHours: number;
  baseTime: string;
  playing: boolean;
  showHeatmap: boolean;
  metric: HeatmapMetric;
  onHourChange: (hour: number) => void;
  onTogglePlay: () => void;
  onToggleHeatmap: () => void;
  onMetricChange: (metric: HeatmapMetric) => void;
}

const METRICS: { id: HeatmapMetric; label: string; icon: React.ReactNode }[] = [
  { id: "risk", label: "Risk", icon: <ShieldAlert className="h-3.5 w-3.5" /> },
  { id: "wind", label: "Wind", icon: <Wind className="h-3.5 w-3.5" /> },
  { id: "rain", label: "Rain", icon: <CloudRain className="h-3.5 w-3.5" /> },
  { id: "snow", label: "Snow", icon: <Snowflake className="h-3.5 w-3.5" /> },
];

export function ForecastSlider({
  hourOffset,
  maxHours,
  baseTime,
  playing,
  showHeatmap,
  metric,
  onHourChange,
  onTogglePlay,
  onToggleHeatmap,
  onMetricChange,
}: ForecastSliderProps) {
  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => {
      onHourChange(hourOffset >= maxHours ? 0 : hourOffset + 1);
    }, 350);
    return () => clearInterval(id);
  }, [playing, hourOffset, maxHours, onHourChange]);

  const currentLabel = (() => {
    try {
      const dt = new Date(baseTime);
      dt.setHours(dt.getHours() + hourOffset);
      return dt.toLocaleString(undefined, {
        weekday: "short",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
    } catch {
      return `+${hourOffset}h`;
    }
  })();

  return (
    <div className="absolute bottom-4 left-4 right-4 z-20 mx-auto max-w-3xl rounded-2xl border border-slate-700/70 bg-slate-950/90 px-4 py-3 shadow-2xl backdrop-blur-md">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onTogglePlay}
            className="flex h-7 w-7 items-center justify-center rounded-full bg-sky-500 text-slate-950 transition hover:bg-sky-400"
            aria-label={playing ? "Pause forecast playback" : "Play forecast"}
          >
            {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5 translate-x-[0.5px]" />}
          </button>
          <div>
            <div className="text-xs font-semibold text-slate-100">
              +{hourOffset}h Forecast <span className="font-normal text-slate-400">· {currentLabel}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <div className="flex items-center rounded-lg border border-slate-800 bg-slate-900 p-0.5">
            {METRICS.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onMetricChange(m.id)}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition ${
                  metric === m.id ? "bg-slate-700 text-slate-100" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {m.icon}
                {m.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onToggleHeatmap}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
              showHeatmap
                ? "border-sky-500/50 bg-sky-500/15 text-sky-200"
                : "border-slate-700 bg-slate-900 text-slate-400"
            }`}
          >
            {showHeatmap ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            Heatmap
          </button>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <span className="text-[10px] font-medium text-slate-400">0h</span>
        <input
          type="range"
          min={0}
          max={maxHours}
          step={1}
          value={hourOffset}
          onChange={(e) => onHourChange(Number(e.target.value))}
          className="forecast-slider flex-1 cursor-pointer"
        />
        <span className="text-[10px] font-medium text-slate-400">{maxHours}h</span>
      </div>
    </div>
  );
}
