export type Measurement =
  | { kind: "blood_pressure"; systolic: number; diastolic: number; pulse: number | null }
  | { kind: "blood_glucose"; mg_dl: number; fasting: boolean }
  | { kind: "symptom"; text: string };

export type HealthLog = { id: string; recorded_at: string; measurement: Measurement };

export type Contact = {
  id: string;
  priority: number;
  details: { name: string; phone: string; relation: string };
};
export type Alert = {
  id: string;
  deliveries: { name: string; phone: string; status: "pending" | "sent" | "simulated" | "failed" }[];
};

export type Medication = {
  id: string;
  details: { name: string; dose: string };
  reminder_times: string[];
};
export type Reminder = {
  id: string;
  due_at: string;
  name: string;
  dose: string;
  state: "upcoming" | "due" | "missed" | "taken" | "skipped";
};

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`request failed with status ${status}`);
  }
}

export type Interpretation = {
  intent: "measurement" | "emergency" | "confirm" | "reject" | "unclear";
  transcript: string;
  measurement: Measurement | null;
};

async function send<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(0);
  }
  if (!response.ok) throw new ApiError(response.status);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function api<T = void>(path: string, method = "GET", body?: unknown): Promise<T> {
  return send<T>(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export function interpretAudio(audio: Blob, expect: "command" | "confirmation" | "alert"): Promise<Interpretation> {
  return send<Interpretation>(`/voice/interpret?expect=${expect}`, {
    method: "POST",
    headers: { "Content-Type": audio.type || "audio/webm" },
    body: audio,
  });
}
