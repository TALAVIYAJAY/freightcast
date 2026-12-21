export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";

export type HeatmapMetric = "risk" | "wind" | "rain" | "snow";

export interface GeoPlace {
  label: string;
  name: string;
  lat: number;
  lon: number;
  admin1?: string;
  country?: string;
}

export interface Checkpoint {
  index: number;
  lat: number;
  lon: number;
  distance_miles: number;
  eta_minutes: number;
  eta: string;
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  precip_in_hr: number;
  risk_level: RiskLevel;
  risk_score: number;
  wind_risk: RiskLevel;
  rain_risk: RiskLevel;
  snow_risk: RiskLevel;
  load_override: string | null;
  reasons: string[];
}

export interface RouteSummary {
  total_distance_miles: number;
  duration_minutes: number;
  avg_risk_score: number;
  max_risk_level: RiskLevel;
  low_miles: number;
  moderate_miles: number;
  high_miles: number;
  severe_miles: number;
  no_travel_miles: number;
  has_no_travel: boolean;
  load_overrides_count: number;
  checkpoint_count: number;
  name?: string;
  reason?: string;
}

export interface RouteOption {
  index: number;
  name: string;
  is_recommended: boolean;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  summary: RouteSummary;
  checkpoints: Checkpoint[];
}

export interface HeatmapPoint {
  lat: number;
  lon: number;
  /** Compact hourly tuple: [risk_score (1..5), wind_mph, rain_in_hr, snow_in_hr] */
  hourly: [number, number, number, number][];
}

export interface HeatmapPayload {
  base_time: string;
  hours: number;
  points: HeatmapPoint[];
}

export interface TripDetail {
  id: string;
  origin_label: string;
  origin_lat: number;
  origin_lon: number;
  destination_label: string;
  destination_lat: number;
  destination_lon: number;
  departure_time: string;
  load_weight_lb: number;
  interval_miles: number;
  recommended_route_index: number;
  recommended_summary: RouteSummary;
  routes_payload: RouteOption[];
  heatmap_payload: HeatmapPayload;
  briefing_text: string;
  briefing_source: "gemini" | "deterministic" | string;
  created_at: string;
}

export interface TripHistoryItem {
  id: string;
  origin_label: string;
  destination_label: string;
  departure_time: string;
  load_weight_lb: number;
  interval_miles: number;
  recommended_route_index: number;
  recommended_summary: RouteSummary;
  briefing_source: string;
  created_at: string;
}

export interface AnalyzePayload {
  origin: string;
  destination: string;
  origin_lat?: number;
  origin_lon?: number;
  destination_lat?: number;
  destination_lon?: number;
  departure_time: string;
  load_weight_lb: number;
  interval_miles: 10 | 25 | 50;
}
