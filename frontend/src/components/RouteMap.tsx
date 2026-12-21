"use client";

import { useEffect, useRef } from "react";
import maplibregl, { type GeoJSONSource } from "maplibre-gl";
import { RISK_COLORS, RISK_LABELS, ROUTE_COLORS, formatEta } from "@/lib/format";
import type { HeatmapMetric, HeatmapPayload, RouteOption } from "@/types/routing";

interface RouteMapProps {
  routes: RouteOption[];
  selectedRouteIndex: number;
  heatmap: HeatmapPayload | null;
  hourOffset: number;
  showHeatmap: boolean;
  metric: HeatmapMetric;
  onSelectRoute: (index: number) => void;
}

const FREE_OSM_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "osm-base",
      type: "raster",
      source: "osm",
      minzoom: 0,
      maxzoom: 19,
      paint: {
        // Subtle muted tone so route lines and weather heatmap stand out clearly
        "raster-brightness-max": 0.78,
        "raster-saturation": -0.35,
        "raster-contrast": 0.08,
      },
    },
  ],
};

function normalizeIntensity(tuple: [number, number, number, number], metric: HeatmapMetric): number {
  const [riskScore, wind, rain, snow] = tuple;
  if (metric === "wind") return Math.min(1, wind / 60);
  if (metric === "rain") return Math.min(1, rain / 1.2);
  if (metric === "snow") return Math.min(1, snow / 3.5);
  // Combined risk score 1..5 -> 0.12..1.0
  return Math.min(1, Math.max(0.12, (riskScore - 0.5) / 4.5));
}

function buildHeatmapGeoJson(heatmap: HeatmapPayload | null, hourOffset: number, metric: HeatmapMetric) {
  if (!heatmap || !heatmap.points.length) {
    return { type: "FeatureCollection" as const, features: [] };
  }
  const idx = Math.max(0, Math.min(heatmap.hours - 1, hourOffset));
  return {
    type: "FeatureCollection" as const,
    features: heatmap.points.map((pt) => {
      const tuple = pt.hourly[idx] || [1, 0, 0, 0];
      return {
        type: "Feature" as const,
        properties: {
          intensity: normalizeIntensity(tuple, metric),
          risk: tuple[0],
          wind: tuple[1],
          rain: tuple[2],
          snow: tuple[3],
        },
        geometry: {
          type: "Point" as const,
          coordinates: [pt.lon, pt.lat],
        },
      };
    }),
  };
}

function buildRoutesGeoJson(routes: RouteOption[], selectedIndex: number) {
  return {
    type: "FeatureCollection" as const,
    features: routes.map((r) => ({
      type: "Feature" as const,
      properties: {
        index: r.index,
        name: r.name,
        color: ROUTE_COLORS[r.index % ROUTE_COLORS.length],
        selected: r.index === selectedIndex ? 1 : 0,
        recommended: r.is_recommended ? 1 : 0,
      },
      geometry: r.geometry,
    })),
  };
}

function buildCheckpointsGeoJson(routes: RouteOption[], selectedIndex: number) {
  const selected = routes[selectedIndex];
  if (!selected) return { type: "FeatureCollection" as const, features: [] };

  return {
    type: "FeatureCollection" as const,
    features: selected.checkpoints.map((cp) => ({
      type: "Feature" as const,
      properties: {
        distance_miles: cp.distance_miles,
        eta: cp.eta,
        wind_mph: cp.wind_mph,
        rain_in_hr: cp.rain_in_hr,
        snow_in_hr: cp.snow_in_hr,
        risk_level: cp.risk_level,
        risk_label: RISK_LABELS[cp.risk_level],
        color: RISK_COLORS[cp.risk_level],
        load_override: cp.load_override || "",
        reasons: (cp.reasons || []).join(" · "),
      },
      geometry: {
        type: "Point" as const,
        coordinates: [cp.lon, cp.lat],
      },
    })),
  };
}

export function RouteMap({
  routes,
  selectedRouteIndex,
  heatmap,
  hourOffset,
  showHeatmap,
  metric,
  onSelectRoute,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const readyRef = useRef(false);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: FREE_OSM_STYLE,
      center: [-96.5, 39.5],
      zoom: 4,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

    map.on("load", () => {
      map.addSource("corridor-heatmap", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "corridor-heatmap-layer",
        type: "heatmap",
        source: "corridor-heatmap",
        paint: {
          "heatmap-weight": ["interpolate", ["linear"], ["get", "intensity"], 0, 0, 1, 1],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.85, 8, 1.5],
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 30, 6, 48, 9, 65],
          "heatmap-opacity": 0.68,
          "heatmap-color": [
            "interpolate",
            ["linear"],
            ["heatmap-density"],
            0,
            "rgba(0,0,0,0)",
            0.2,
            "rgba(34,197,94,0.45)",
            0.45,
            "rgba(234,179,8,0.65)",
            0.7,
            "rgba(249,115,22,0.8)",
            0.9,
            "rgba(239,68,68,0.92)",
            1,
            "rgba(127,29,29,0.98)",
          ],
        },
      });

      map.addSource("routes-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "routes-unselected",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "selected"], 0],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 4,
          "line-opacity": 0.45,
          "line-dasharray": [2, 1.5],
        },
      });

      map.addLayer({
        id: "routes-selected-glow",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "selected"], 1],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 10,
          "line-opacity": 0.25,
        },
      });

      map.addLayer({
        id: "routes-selected",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "selected"], 1],
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 5,
          "line-opacity": 0.95,
        },
      });

      map.addSource("checkpoints-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "checkpoints-layer",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, 4.5, 8, 7],
          "circle-color": ["get", "color"],
          "circle-stroke-width": 1.6,
          "circle-stroke-color": "#0f172a",
        },
      });

      map.on("click", "routes-unselected", (e) => {
        const idx = e.features?.[0]?.properties?.index;
        if (typeof idx === "number") onSelectRouteRef.current(idx);
      });

      map.on("mouseenter", "routes-unselected", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "routes-unselected", () => {
        map.getCanvas().style.cursor = "";
      });

      map.on("mouseenter", "checkpoints-layer", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "checkpoints-layer", () => {
        map.getCanvas().style.cursor = "";
      });

      map.on("click", "checkpoints-layer", (e) => {
        const feat = e.features?.[0];
        if (!feat || feat.geometry.type !== "Point") return;
        const p = feat.properties || {};
        const coords = feat.geometry.coordinates as [number, number];

        const overrideHtml = p.load_override
          ? `<div style="margin-top:6px;padding:4px 6px;border-radius:6px;background:rgba(245,158,11,0.18);color:#fcd34d;font-size:11px;">${p.load_override}</div>`
          : "";

        const html = `
          <div style="font-size:12px;line-height:1.45;min-width:190px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
              <strong>Mile ${Number(p.distance_miles).toFixed(0)}</strong>
              <span style="padding:1px 6px;border-radius:999px;font-size:10px;font-weight:700;background:${p.color};color:#fff;">
                ${p.risk_label}
              </span>
            </div>
            <div style="color:#94a3b8;font-size:11px;margin-bottom:6px;">ETA: ${formatEta(String(p.eta))}</div>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:4px;text-align:center;font-size:11px;">
              <div style="background:rgba(30,41,59,0.9);padding:4px;border-radius:6px;">
                <div style="color:#94a3b8;font-size:10px;">Wind</div>
                <strong>${Number(p.wind_mph).toFixed(1)}</strong> <span style="font-size:9px;">mph</span>
              </div>
              <div style="background:rgba(30,41,59,0.9);padding:4px;border-radius:6px;">
                <div style="color:#94a3b8;font-size:10px;">Rain</div>
                <strong>${Number(p.rain_in_hr).toFixed(2)}</strong> <span style="font-size:9px;">in/h</span>
              </div>
              <div style="background:rgba(30,41,59,0.9);padding:4px;border-radius:6px;">
                <div style="color:#94a3b8;font-size:10px;">Snow</div>
                <strong>${Number(p.snow_in_hr).toFixed(2)}</strong> <span style="font-size:9px;">in/h</span>
              </div>
            </div>
            ${overrideHtml}
          </div>
        `;

        popupRef.current?.remove();
        popupRef.current = new maplibregl.Popup({ offset: 10 }).setLngLat(coords).setHTML(html).addTo(map);
      });

      readyRef.current = true;
    });

    mapRef.current = map;
    return () => {
      popupRef.current?.remove();
      map.remove();
      mapRef.current = null;
      readyRef.current = false;
    };
  }, []);

  // Update routes & fit bounds when routes change
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const apply = () => {
      const routeSrc = map.getSource("routes-source") as GeoJSONSource | undefined;
      const cpSrc = map.getSource("checkpoints-source") as GeoJSONSource | undefined;
      routeSrc?.setData(buildRoutesGeoJson(routes, selectedRouteIndex));
      cpSrc?.setData(buildCheckpointsGeoJson(routes, selectedRouteIndex));
    };

    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [routes, selectedRouteIndex]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !routes.length) return;

    const fit = () => {
      const bounds = new maplibregl.LngLatBounds();
      for (const r of routes) {
        for (const coord of r.geometry.coordinates) {
          bounds.extend(coord);
        }
      }
      if (!bounds.isEmpty()) {
        map.fitBounds(bounds, { padding: { top: 60, right: 60, bottom: 130, left: 60 }, duration: 700 });
      }
    };

    if (readyRef.current) fit();
    else map.once("load", fit);
  }, [routes]);

  // Fast client-side heatmap updates (zero network calls while scrubbing)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const apply = () => {
      const src = map.getSource("corridor-heatmap") as GeoJSONSource | undefined;
      src?.setData(buildHeatmapGeoJson(heatmap, hourOffset, metric));
      if (map.getLayer("corridor-heatmap-layer")) {
        map.setLayoutProperty("corridor-heatmap-layer", "visibility", showHeatmap ? "visible" : "none");
      }
    };

    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [heatmap, hourOffset, showHeatmap, metric]);

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />

      {/* Compact Risk Legend */}
      <div className="absolute right-12 top-3 z-10 flex items-center gap-2 rounded-lg border border-slate-700/70 bg-slate-950/85 px-2.5 py-1.5 text-[10px] text-slate-300 backdrop-blur-sm">
        {(["low", "moderate", "high", "severe", "no_travel"] as const).map((lvl) => (
          <span key={lvl} className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: RISK_COLORS[lvl] }} />
            {RISK_LABELS[lvl]}
          </span>
        ))}
      </div>
    </div>
  );
}
