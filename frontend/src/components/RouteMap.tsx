"use client";

import { useEffect, useRef, useState } from "react";
import maplibregl, { type GeoJSONSource } from "maplibre-gl";
import { Maximize2 } from "lucide-react";
import { RISK_COLORS, RISK_LABELS, ROUTE_COLORS, formatEta } from "@/lib/format";
import type { Checkpoint, HeatmapMetric, HeatmapPayload, RouteOption } from "@/types/routing";

type BasemapMode = "dark" | "street" | "satellite";

interface RouteMapProps {
  routes: RouteOption[];
  selectedRouteIndex: number;
  heatmap: HeatmapPayload | null;
  hourOffset: number;
  showHeatmap: boolean;
  metric: HeatmapMetric;
  onSelectRoute: (index: number) => void;
}

// Base raster layers only; reference labels are inserted ABOVE the weather wash so city names stay sharp.
const MAP_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    darkBase: {
      type: "raster",
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      attribution: "Tiles &copy; Esri",
    },
    darkRef: {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
    },
    streetBase: {
      type: "raster",
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      attribution: "Tiles &copy; Esri",
    },
    satBase: {
      type: "raster",
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      attribution: "Tiles &copy; Esri",
    },
  },
  layers: [
    { id: "base-dark", type: "raster", source: "darkBase", minzoom: 0, maxzoom: 19, layout: { visibility: "visible" } },
    { id: "base-street", type: "raster", source: "streetBase", minzoom: 0, maxzoom: 19, layout: { visibility: "none" } },
    { id: "base-sat", type: "raster", source: "satBase", minzoom: 0, maxzoom: 19, layout: { visibility: "none" } },
  ],
};

function washColorForMetric(tuple: [number, number, number, number], metric: HeatmapMetric): string {
  const [riskScore, wind, rain, snow] = tuple;
  if (metric === "wind") {
    if (wind >= 55) return RISK_COLORS.no_travel;
    if (wind >= 45) return RISK_COLORS.severe;
    if (wind >= 35) return RISK_COLORS.high;
    if (wind >= 25) return RISK_COLORS.moderate;
    return "#22c55e";
  }
  if (metric === "rain") {
    if (rain > 1.0) return RISK_COLORS.no_travel;
    if (rain >= 0.5) return RISK_COLORS.severe;
    if (rain >= 0.25) return RISK_COLORS.high;
    if (rain >= 0.1) return RISK_COLORS.moderate;
    return rain > 0 ? "#38bdf8" : "#0ea5e9";
  }
  if (metric === "snow") {
    if (snow > 3.0) return RISK_COLORS.no_travel;
    if (snow >= 2.0) return RISK_COLORS.severe;
    if (snow >= 1.0) return RISK_COLORS.high;
    if (snow >= 0.5) return RISK_COLORS.moderate;
    return snow > 0 ? "#bae6fd" : "#7dd3fc";
  }
  if (riskScore >= 5) return RISK_COLORS.no_travel;
  if (riskScore >= 4) return RISK_COLORS.severe;
  if (riskScore >= 3) return RISK_COLORS.high;
  if (riskScore >= 2) return RISK_COLORS.moderate;
  return "#10b981";
}

function washOpacityForMetric(tuple: [number, number, number, number], metric: HeatmapMetric): number {
  const [riskScore, wind, rain, snow] = tuple;
  if (metric === "rain") return rain > 0 ? Math.min(0.62, 0.25 + rain * 0.45) : 0.0;
  if (metric === "snow") return snow > 0 ? Math.min(0.62, 0.25 + snow * 0.22) : 0.0;
  if (metric === "wind") return Math.min(0.58, 0.14 + Math.min(1, wind / 55) * 0.46);
  // Risk score 1..5 -> calm translucent green for Low, strong vivid glow for Moderate+
  if (riskScore >= 5) return 0.65;
  if (riskScore >= 4) return 0.56;
  if (riskScore >= 3) return 0.48;
  if (riskScore >= 2) return 0.4;
  return 0.18;
}

function buildWeatherWashGeoJson(heatmap: HeatmapPayload | null, hourOffset: number, metric: HeatmapMetric) {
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
          color: washColorForMetric(tuple, metric),
          opacity: washOpacityForMetric(tuple, metric),
          severity: tuple[0],
        },
        geometry: {
          type: "Point" as const,
          coordinates: [pt.lon, pt.lat],
        },
      };
    }),
  };
}

function buildUnselectedRoutesGeoJson(routes: RouteOption[], selectedIndex: number) {
  return {
    type: "FeatureCollection" as const,
    features: routes
      .filter((r) => r.index !== selectedIndex)
      .map((r) => ({
        type: "Feature" as const,
        properties: {
          index: r.index,
          name: r.name,
          color: ROUTE_COLORS[r.index % ROUTE_COLORS.length],
        },
        geometry: r.geometry,
      })),
  };
}

function closestCoordIndex(coords: [number, number][], lat: number, lon: number, startIdx: number): number {
  let bestIdx = startIdx;
  let bestDist = Infinity;
  for (let i = startIdx; i < coords.length; i++) {
    const dx = coords[i][0] - lon;
    const dy = coords[i][1] - lat;
    const d = dx * dx + dy * dy;
    if (d < bestDist) {
      bestDist = d;
      bestIdx = i;
    } else if (i > startIdx + 20 && d > bestDist * 4) {
      break;
    }
  }
  return bestIdx;
}

/** Split the selected route polyline into color-coded segments matching each checkpoint's risk level. */
function buildSelectedRiskSegmentsGeoJson(route: RouteOption | undefined) {
  if (!route || !route.geometry.coordinates.length) {
    return { type: "FeatureCollection" as const, features: [] };
  }
  const coords = route.geometry.coordinates;
  const cps: Checkpoint[] = route.checkpoints || [];
  if (cps.length < 2) {
    return {
      type: "FeatureCollection" as const,
      features: [
        {
          type: "Feature" as const,
          properties: { color: ROUTE_COLORS[route.index % ROUTE_COLORS.length] },
          geometry: route.geometry,
        },
      ],
    };
  }

  const features = [];
  let cursor = 0;
  for (let i = 0; i < cps.length - 1; i++) {
    const nextIdx =
      i === cps.length - 2
        ? coords.length - 1
        : Math.max(cursor + 1, closestCoordIndex(coords, cps[i + 1].lat, cps[i + 1].lon, cursor));
    const slice = coords.slice(cursor, Math.min(coords.length, nextIdx + 1));
    if (slice.length >= 2) {
      features.push({
        type: "Feature" as const,
        properties: { color: RISK_COLORS[cps[i].risk_level] },
        geometry: { type: "LineString" as const, coordinates: slice },
      });
    }
    cursor = Math.min(coords.length - 1, nextIdx);
  }
  return { type: "FeatureCollection" as const, features };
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
        risk_score: cp.risk_score,
        risk_label: RISK_LABELS[cp.risk_level],
        color: RISK_COLORS[cp.risk_level],
        load_override: cp.load_override || "",
      },
      geometry: {
        type: "Point" as const,
        coordinates: [cp.lon, cp.lat],
      },
    })),
  };
}

function createPinElement(letter: string, bgColor: string): HTMLDivElement {
  const el = document.createElement("div");
  el.textContent = letter;
  el.style.width = "24px";
  el.style.height = "24px";
  el.style.borderRadius = "9999px";
  el.style.backgroundColor = bgColor;
  el.style.border = "2.5px solid #f8fafc";
  el.style.color = "#f8fafc";
  el.style.fontSize = "11px";
  el.style.fontWeight = "800";
  el.style.display = "flex";
  el.style.alignItems = "center";
  el.style.justifyContent = "center";
  el.style.boxShadow = "0 4px 12px rgba(0, 0, 0, 0.55)";
  return el;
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
  const hoverPopupRef = useRef<maplibregl.Popup | null>(null);
  const endpointMarkersRef = useRef<maplibregl.Marker[]>([]);
  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;

  const [basemap, setBasemap] = useState<BasemapMode>("dark");

  const fitAllRoutes = () => {
    const map = mapRef.current;
    if (!map || !routes.length) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const r of routes) {
      for (const coord of r.geometry.coordinates) bounds.extend(coord);
    }
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, { padding: { top: 75, right: 75, bottom: 145, left: 75 }, duration: 650 });
    }
  };

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: MAP_STYLE,
      center: [-96.5, 39.5],
      zoom: 4,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

    map.on("load", () => {
      // 1. Value-based corridor weather wash (TRUE colors — never fakes red/orange from overlapping point density!)
      map.addSource("corridor-heatmap", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "corridor-weather-wash",
        type: "circle",
        source: "corridor-heatmap",
        paint: {
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["zoom"],
            3,
            ["case", [">=", ["get", "severity"], 2], 22, 16],
            6,
            ["case", [">=", ["get", "severity"], 2], 36, 26],
            9,
            ["case", [">=", ["get", "severity"], 2], 52, 38],
          ],
          "circle-color": ["get", "color"],
          "circle-opacity": ["get", "opacity"],
          "circle-blur": 0.95,
        },
      });

      // 2. City & highway reference labels rendered ABOVE the weather wash so text stays sharp
      map.addLayer({
        id: "base-ref-labels",
        type: "raster",
        source: "darkRef",
        minzoom: 0,
        maxzoom: 19,
        layout: { visibility: "visible" },
        paint: { "raster-opacity": 0.9 },
      });

      // 3. Sleek unselected alternate routes (thin dashed, clickable)
      map.addSource("routes-unselected-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "routes-unselected",
        type: "line",
        source: "routes-unselected-source",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 2.5,
          "line-opacity": 0.6,
          "line-dasharray": [2.5, 2],
        },
      });

      // 4. Selected route risk-colored segments with subtle dark casing
      map.addSource("route-selected-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "route-selected-casing",
        type: "line",
        source: "route-selected-source",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": "#020617",
          "line-width": 7,
          "line-opacity": 0.85,
        },
      });
      map.addLayer({
        id: "route-selected-segments",
        type: "line",
        source: "route-selected-source",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 4,
          "line-opacity": 0.98,
        },
      });

      // 5. Smart-sized checkpoints: Low stays tiny & clean; Moderate+ stands out prominently
      map.addSource("checkpoints-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "checkpoints-layer",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["zoom"],
            3,
            ["case", [">=", ["get", "risk_score"], 2], 5.5, 2.8],
            7,
            ["case", [">=", ["get", "risk_score"], 2], 7.5, 4.8],
            10,
            ["case", [">=", ["get", "risk_score"], 2], 9.0, 6.2],
          ],
          "circle-color": ["get", "color"],
          "circle-stroke-width": ["case", [">=", ["get", "risk_score"], 2], 1.8, 1.0],
          "circle-stroke-color": "#0f172a",
        },
      });

      // Click alternate route to switch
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

      // Hover preview on checkpoint dot
      map.on("mouseenter", "checkpoints-layer", (e) => {
        map.getCanvas().style.cursor = "pointer";
        const feat = e.features?.[0];
        if (!feat || feat.geometry.type !== "Point") return;
        const p = feat.properties || {};
        const coords = feat.geometry.coordinates as [number, number];
        hoverPopupRef.current?.remove();
        hoverPopupRef.current = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 12 })
          .setLngLat(coords)
          .setHTML(
            `<div style="font-size:11px;display:flex;align-items:center;gap:6px;">
              <strong>Mi ${Number(p.distance_miles).toFixed(0)}</strong>
              <span style="padding:1px 5px;border-radius:999px;font-size:10px;font-weight:700;background:${p.color};color:#fff;">${p.risk_label}</span>
              <span style="color:#cbd5e1;">${Number(p.wind_mph).toFixed(0)} mph</span>
            </div>`
          )
          .addTo(map);
      });
      map.on("mouseleave", "checkpoints-layer", () => {
        map.getCanvas().style.cursor = "";
        hoverPopupRef.current?.remove();
      });

      // Full click popup on checkpoint dot
      map.on("click", "checkpoints-layer", (e) => {
        hoverPopupRef.current?.remove();
        const feat = e.features?.[0];
        if (!feat || feat.geometry.type !== "Point") return;
        const p = feat.properties || {};
        const coords = feat.geometry.coordinates as [number, number];

        const overrideHtml = p.load_override
          ? `<div style="margin-top:6px;padding:4px 6px;border-radius:6px;background:rgba(245,158,11,0.18);color:#fcd34d;font-size:11px;">${p.load_override}</div>`
          : "";

        const html = `
          <div style="font-size:12px;line-height:1.45;min-width:195px;">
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
        popupRef.current = new maplibregl.Popup({ offset: 12 }).setLngLat(coords).setHTML(html).addTo(map);
      });

      readyRef.current = true;
    });

    mapRef.current = map;
    return () => {
      endpointMarkersRef.current.forEach((m) => m.remove());
      endpointMarkersRef.current = [];
      hoverPopupRef.current?.remove();
      popupRef.current?.remove();
      map.remove();
      mapRef.current = null;
      readyRef.current = false;
    };
  }, []);

  // Switch basemap visibility cleanly without remounting the map
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      map.setLayoutProperty("base-dark", "visibility", basemap === "dark" ? "visible" : "none");
      map.setLayoutProperty("base-street", "visibility", basemap === "street" ? "visible" : "none");
      map.setLayoutProperty("base-sat", "visibility", basemap === "satellite" ? "visible" : "none");
      map.setLayoutProperty("base-ref-labels", "visibility", basemap === "street" ? "none" : "visible");
    };
    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [basemap]);

  // Update routes, risk-colored segments, checkpoints, and HTML A/B markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      const selected = routes[selectedRouteIndex];
      (map.getSource("routes-unselected-source") as GeoJSONSource | undefined)?.setData(
        buildUnselectedRoutesGeoJson(routes, selectedRouteIndex)
      );
      (map.getSource("route-selected-source") as GeoJSONSource | undefined)?.setData(
        buildSelectedRiskSegmentsGeoJson(selected)
      );
      (map.getSource("checkpoints-source") as GeoJSONSource | undefined)?.setData(
        buildCheckpointsGeoJson(routes, selectedRouteIndex)
      );

      // Replace crisp HTML A/B endpoint markers (zero font-glyph dependency)
      endpointMarkersRef.current.forEach((m) => m.remove());
      endpointMarkersRef.current = [];
      if (selected && selected.geometry.coordinates.length >= 2) {
        const coords = selected.geometry.coordinates;
        const startMarker = new maplibregl.Marker({ element: createPinElement("A", "#10b981") })
          .setLngLat(coords[0])
          .addTo(map);
        const endMarker = new maplibregl.Marker({ element: createPinElement("B", "#0ea5e9") })
          .setLngLat(coords[coords.length - 1])
          .addTo(map);
        endpointMarkersRef.current.push(startMarker, endMarker);
      }
    };
    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [routes, selectedRouteIndex]);

  useEffect(() => {
    if (!routes.length) return;
    const map = mapRef.current;
    if (!map) return;
    if (readyRef.current) fitAllRoutes();
    else map.once("load", fitAllRoutes);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routes]);

  // Fast client-side weather wash updates (zero network calls while scrubbing)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      const src = map.getSource("corridor-heatmap") as GeoJSONSource | undefined;
      src?.setData(buildWeatherWashGeoJson(heatmap, hourOffset, metric));
      if (map.getLayer("corridor-weather-wash")) {
        map.setLayoutProperty("corridor-weather-wash", "visibility", showHeatmap ? "visible" : "none");
      }
    };
    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [heatmap, hourOffset, showHeatmap, metric]);

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />

      {/* Basemap Switcher (top-left) */}
      <div className="absolute left-3 top-3 z-10 flex items-center gap-0.5 rounded-lg border border-slate-700/70 bg-slate-950/85 p-0.5 text-[11px] backdrop-blur-sm">
        {(["dark", "street", "satellite"] as const).map((mode) => (
          <button
            key={mode}
            type="button"
            onClick={() => setBasemap(mode)}
            className={`rounded-md px-2.5 py-1 font-medium capitalize transition ${
              basemap === mode ? "bg-sky-500/25 text-sky-200" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {mode}
          </button>
        ))}
      </div>

      {/* Risk Legend + Fit Route button (top-right) */}
      <div className="absolute right-12 top-3 z-10 flex items-center gap-2">
        <div className="hidden items-center gap-2 rounded-lg border border-slate-700/70 bg-slate-950/85 px-2.5 py-1.5 text-[10px] text-slate-300 backdrop-blur-sm sm:flex">
          {(["low", "moderate", "high", "severe", "no_travel"] as const).map((lvl) => (
            <span key={lvl} className="inline-flex items-center gap-1">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: RISK_COLORS[lvl] }} />
              {RISK_LABELS[lvl]}
            </span>
          ))}
        </div>
        {routes.length > 0 && (
          <button
            type="button"
            onClick={fitAllRoutes}
            title="Fit all routes"
            className="flex h-7 w-7 items-center justify-center rounded-lg border border-slate-700/70 bg-slate-950/85 text-slate-300 backdrop-blur-sm transition hover:border-sky-500/60 hover:text-sky-200"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    </div>
  );
}
