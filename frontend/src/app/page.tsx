"use client";

import { useEffect, useState } from "react";
import { AlertCircle, History, Trash2, Truck } from "lucide-react";
import { BriefingCard } from "@/components/BriefingCard";
import { ForecastSlider } from "@/components/ForecastSlider";
import { RouteCard } from "@/components/RouteCard";
import { RouteMap } from "@/components/RouteMap";
import { SearchForm } from "@/components/SearchForm";
import { analyzeRoutes, deleteTrip, fetchTripDetail, fetchTripHistory } from "@/lib/api";
import { formatEta } from "@/lib/format";
import type { AnalyzePayload, HeatmapMetric, TripDetail, TripHistoryItem } from "@/types/routing";

export default function HomePage() {
  const [trip, setTrip] = useState<TripDetail | null>(null);
  const [history, setHistory] = useState<TripHistoryItem[]>([]);
  const [selectedRouteIndex, setSelectedRouteIndex] = useState(0);
  const [hourOffset, setHourOffset] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [metric, setMetric] = useState<HeatmapMetric>("risk");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = async () => {
    try {
      const items = await fetchTripHistory();
      setHistory(items);
    } catch {
      // Backend might be offline on first paint; keep UI clean
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleAnalyze = async (payload: AnalyzePayload) => {
    setLoading(true);
    setError(null);
    setPlaying(false);
    try {
      const result = await analyzeRoutes(payload);
      setTrip(result);
      setSelectedRouteIndex(result.recommended_route_index);
      setHourOffset(0);
      loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze routes.");
    } finally {
      setLoading(false);
    }
  };

  const handleOpenHistory = async (id: string) => {
    setLoading(true);
    setError(null);
    setPlaying(false);
    try {
      const detail = await fetchTripDetail(id);
      setTrip(detail);
      setSelectedRouteIndex(detail.recommended_route_index);
      setHourOffset(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load saved trip.");
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteHistory = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    try {
      await deleteTrip(id);
      setHistory((prev) => prev.filter((item) => item.id !== id));
      if (trip?.id === id) setTrip(null);
    } catch {
      // ignore transient error
    }
  };

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 lg:flex-row">
      {/* Left Control & Results Sidebar */}
      <aside className="sidebar-scroll flex w-full flex-col gap-3 overflow-y-auto border-b border-slate-800 bg-slate-950 p-4 lg:h-full lg:w-[410px] lg:shrink-0 lg:border-b-0 lg:border-r">
        <header className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <Truck className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-100">FreightCast</h1>
              <p className="text-[11px] text-slate-400">Weather-Aware Truck Routing</p>
            </div>
          </div>
          <span className="rounded-full border border-slate-800 bg-slate-900 px-2.5 py-0.5 text-[10px] font-medium text-slate-400">
            0–48h Forecast
          </span>
        </header>

        <SearchForm loading={loading} onSubmit={handleAnalyze} />

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-950/50 p-2.5 text-xs text-red-200">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
            <span>{error}</span>
          </div>
        )}

        {trip && (
          <>
            <BriefingCard text={trip.briefing_text} source={trip.briefing_source} />

            <section className="space-y-2">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Route Options ({trip.routes_payload.length})
                </h2>
                <span className="text-[11px] text-slate-500">
                  {trip.load_weight_lb.toLocaleString()} lb · {trip.interval_miles} mi steps
                </span>
              </div>

              {trip.routes_payload.map((route) => (
                <RouteCard
                  key={route.index}
                  route={route}
                  selected={selectedRouteIndex === route.index}
                  onSelect={() => setSelectedRouteIndex(route.index)}
                />
              ))}
            </section>
          </>
        )}

        {history.length > 0 && (
          <section className="mt-1 space-y-1.5 border-t border-slate-800/80 pt-3">
            <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <History className="h-3.5 w-3.5" /> Recent Trips
            </h2>
            <div className="space-y-1">
              {history.slice(0, 6).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleOpenHistory(item.id)}
                  className="group flex w-full items-center justify-between rounded-lg border border-slate-800/70 bg-slate-900/40 px-2.5 py-2 text-left text-xs transition hover:border-slate-700 hover:bg-slate-800/60"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-slate-200">
                      {item.origin_label} → {item.destination_label}
                    </div>
                    <div className="text-[10px] text-slate-400">
                      {formatEta(item.departure_time)} · {item.load_weight_lb.toLocaleString()} lb · Every{" "}
                      {item.interval_miles} mi
                    </div>
                  </div>
                  <Trash2
                    onClick={(e) => handleDeleteHistory(e, item.id)}
                    className="h-3.5 w-3.5 shrink-0 text-slate-500 opacity-0 transition hover:text-red-400 group-hover:opacity-100"
                  />
                </button>
              ))}
            </div>
          </section>
        )}

        {/* Quick rule reference */}
        <footer className="mt-auto rounded-lg border border-slate-800/80 bg-slate-900/40 p-2.5 text-[10px] leading-relaxed text-slate-400">
          <div className="mb-0.5 font-semibold text-slate-300">Load-Weight Wind Overrides</div>
          <div>≥55 mph → No Travel (any load) · 45–54 mph + &gt;30k lb → No Travel · 35–44 mph + &gt;40k lb → Severe</div>
        </footer>
      </aside>

      {/* Right Full-Height Interactive Map */}
      <main className="relative min-h-[420px] flex-1">
        <RouteMap
          routes={trip?.routes_payload || []}
          selectedRouteIndex={selectedRouteIndex}
          heatmap={trip?.heatmap_payload || null}
          hourOffset={hourOffset}
          showHeatmap={showHeatmap}
          metric={metric}
          onSelectRoute={setSelectedRouteIndex}
        />

        {trip?.heatmap_payload && (
          <ForecastSlider
            hourOffset={hourOffset}
            maxHours={Math.max(0, (trip.heatmap_payload.hours || 49) - 1)}
            baseTime={trip.heatmap_payload.base_time}
            playing={playing}
            showHeatmap={showHeatmap}
            metric={metric}
            onHourChange={setHourOffset}
            onTogglePlay={() => setPlaying((p) => !p)}
            onToggleHeatmap={() => setShowHeatmap((s) => !s)}
            onMetricChange={setMetric}
          />
        )}

        {!trip && !loading && (
          <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center p-6">
            <div className="max-w-sm rounded-2xl border border-slate-700/70 bg-slate-950/80 p-5 text-center backdrop-blur-md">
              <Truck className="mx-auto mb-2 h-8 w-8 text-sky-400" />
              <h2 className="text-sm font-semibold text-slate-100">Plan a Safer Haul</h2>
              <p className="mt-1 text-xs text-slate-400">
                Enter your origin, destination, departure time, and load weight to compare 3 routes with ETA-synced
                weather checkpoints and a 0–48 hour corridor heatmap.
              </p>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
