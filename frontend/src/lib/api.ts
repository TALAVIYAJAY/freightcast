import type { AnalyzePayload, GeoPlace, TripDetail, TripHistoryItem } from "@/types/routing";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.error === "string") {
        message = body.error;
      } else if (body && typeof body === "object") {
        const firstVal = Object.values(body)[0];
        if (Array.isArray(firstVal) && firstVal[0]) message = String(firstVal[0]);
      }
    } catch {
      // keep default message
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export async function searchPlaces(query: string): Promise<GeoPlace[]> {
  if (query.trim().length < 2) return [];
  const res = await fetch(`${API_BASE}/geocode/?q=${encodeURIComponent(query.trim())}`);
  const data = await handleJson<{ results: GeoPlace[] }>(res);
  return data.results || [];
}

export async function analyzeRoutes(payload: AnalyzePayload): Promise<TripDetail> {
  const res = await fetch(`${API_BASE}/routes/analyze/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleJson<TripDetail>(res);
}

export async function fetchTripHistory(): Promise<TripHistoryItem[]> {
  const res = await fetch(`${API_BASE}/trips/`);
  const data = await handleJson<{ trips: TripHistoryItem[] }>(res);
  return data.trips || [];
}

export async function fetchTripDetail(tripId: string): Promise<TripDetail> {
  const res = await fetch(`${API_BASE}/trips/${tripId}/`);
  return handleJson<TripDetail>(res);
}

export async function deleteTrip(tripId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/trips/${tripId}/`, { method: "DELETE" });
  if (!res.ok && res.status !== 204) {
    throw new Error("Could not delete trip.");
  }
}
