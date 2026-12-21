"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, MapPin, Navigation, Scale, Clock } from "lucide-react";
import { searchPlaces } from "@/lib/api";
import { toLocalDateTimeInput } from "@/lib/format";
import type { AnalyzePayload, GeoPlace } from "@/types/routing";

interface SearchFormProps {
  loading: boolean;
  onSubmit: (payload: AnalyzePayload) => void;
}

function PlaceInput({
  label,
  value,
  placeholder,
  onChange,
  onSelect,
  icon,
}: {
  label: string;
  value: string;
  placeholder: string;
  onChange: (val: string) => void;
  onSelect: (place: GeoPlace) => void;
  icon: React.ReactNode;
}) {
  const [suggestions, setSuggestions] = useState<GeoPlace[]>([]);
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, []);

  useEffect(() => {
    if (!open || value.trim().length < 2) {
      setSuggestions([]);
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await searchPlaces(value);
        setSuggestions(res);
      } catch {
        setSuggestions([]);
      } finally {
        setSearching(false);
      }
    }, 280);
    return () => clearTimeout(timer);
  }, [value, open]);

  return (
    <div ref={containerRef} className="relative">
      <label className="mb-1 block text-xs font-medium text-slate-400">{label}</label>
      <div className="relative flex items-center">
        <span className="pointer-events-none absolute left-3 text-slate-400">{icon}</span>
        <input
          type="text"
          value={value}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            onChange(e.target.value);
            setOpen(true);
          }}
          placeholder={placeholder}
          required
          className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 py-2 pl-9 pr-8 text-sm text-slate-100 placeholder-slate-500 outline-none transition focus:border-sky-500 focus:ring-1 focus:ring-sky-500/40"
        />
        {searching && <Loader2 className="absolute right-2.5 h-3.5 w-3.5 animate-spin text-slate-400" />}
      </div>
      {open && suggestions.length > 0 && (
        <ul className="absolute z-40 mt-1 max-h-48 w-full overflow-y-auto rounded-lg border border-slate-700 bg-slate-900 py-1 shadow-xl">
          {suggestions.map((s) => (
            <li key={`${s.lat}-${s.lon}-${s.label}`}>
              <button
                type="button"
                onClick={() => {
                  onSelect(s);
                  setOpen(false);
                }}
                className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-800"
              >
                <MapPin className="h-3.5 w-3.5 shrink-0 text-sky-400" />
                <span className="truncate">{s.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function SearchForm({ loading, onSubmit }: SearchFormProps) {
  const [originText, setOriginText] = useState("Chicago, IL");
  const [originCoords, setOriginCoords] = useState<{ lat: number; lon: number } | null>({
    lat: 41.8781,
    lon: -87.6298,
  });
  const [destText, setDestText] = useState("Denver, CO");
  const [destCoords, setDestCoords] = useState<{ lat: number; lon: number } | null>({
    lat: 39.7392,
    lon: -104.9903,
  });
  const [departure, setDeparture] = useState(() => toLocalDateTimeInput(new Date(Date.now() + 60 * 60 * 1000)));
  const [loadWeight, setLoadWeight] = useState("38000");
  const [intervalMiles, setIntervalMiles] = useState<10 | 25 | 50>(25);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const depIso = new Date(departure).toISOString();
    onSubmit({
      origin: originText.trim(),
      destination: destText.trim(),
      origin_lat: originCoords?.lat,
      origin_lon: originCoords?.lon,
      destination_lat: destCoords?.lat,
      destination_lon: destCoords?.lon,
      departure_time: depIso,
      load_weight_lb: Math.max(0, Number(loadWeight) || 0),
      interval_miles: intervalMiles,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
      <PlaceInput
        label="Origin"
        value={originText}
        placeholder="e.g. Chicago, IL"
        icon={<MapPin className="h-4 w-4 text-emerald-400" />}
        onChange={(v) => {
          setOriginText(v);
          setOriginCoords(null);
        }}
        onSelect={(p) => {
          setOriginText(p.label);
          setOriginCoords({ lat: p.lat, lon: p.lon });
        }}
      />

      <PlaceInput
        label="Destination"
        value={destText}
        placeholder="e.g. Denver, CO"
        icon={<Navigation className="h-4 w-4 text-sky-400" />}
        onChange={(v) => {
          setDestText(v);
          setDestCoords(null);
        }}
        onSelect={(p) => {
          setDestText(p.label);
          setDestCoords({ lat: p.lat, lon: p.lon });
        }}
      />

      <div className="grid grid-cols-2 gap-2.5">
        <div>
          <label className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-400">
            <Clock className="h-3 w-3" /> Departure
          </label>
          <input
            type="datetime-local"
            value={departure}
            min={toLocalDateTimeInput(new Date())}
            max={toLocalDateTimeInput(new Date(Date.now() + 72 * 60 * 60 * 1000))}
            onChange={(e) => setDeparture(e.target.value)}
            required
            className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-2 text-xs text-slate-100 outline-none focus:border-sky-500"
          />
        </div>
        <div>
          <label className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-400">
            <Scale className="h-3 w-3" /> Load Weight (lb)
          </label>
          <input
            type="number"
            min={0}
            max={120000}
            step={500}
            value={loadWeight}
            onChange={(e) => setLoadWeight(e.target.value)}
            required
            className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-2 text-xs text-slate-100 outline-none focus:border-sky-500"
          />
        </div>
      </div>

      <div>
        <span className="mb-1 block text-xs font-medium text-slate-400">Checkpoint Sampling Interval</span>
        <div className="grid grid-cols-3 gap-1.5">
          {([10, 25, 50] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setIntervalMiles(m)}
              className={`rounded-lg border px-2 py-1.5 text-xs font-medium transition ${
                intervalMiles === m
                  ? "border-sky-500 bg-sky-500/20 text-sky-200"
                  : "border-slate-700/80 bg-slate-900 text-slate-400 hover:border-slate-600 hover:text-slate-200"
              }`}
            >
              Every {m} mi
            </button>
          ))}
        </div>
      </div>

      <button
        type="submit"
        disabled={loading}
        className="flex w-full items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {loading ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            Analyzing Routes & Weather…
          </>
        ) : (
          "Analyze 3 Routes"
        )}
      </button>
    </form>
  );
}
