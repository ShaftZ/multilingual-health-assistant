export type Measurement =
  | { kind: "blood_pressure"; systolic: number; diastolic: number; pulse: number | null }
  | { kind: "blood_glucose"; mg_dl: number; fasting: boolean }
  | { kind: "symptom"; text: string; codes?: string[] };

export type HealthLog = { id: string; recorded_at: string; measurement: Measurement; alert_id: string | null };

export type Contact = {
  id: string;
  priority: number;
  details: { name: string; phone: string; relation: string; email: string; telegram_chat_id: string };
};
export type Alert = {
  id: string;
  shared: boolean;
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
  measurements: Measurement[];
  medication_taken: boolean | null;
  doses: { id: string; due_at: string; name: string; dose: string }[];
  doubts: ("unusual_value" | "differs_from_history" | "low_confidence")[];
  rejected: ("blood_pressure" | "blood_glucose")[];
};

export async function synthesize(message: string, language: string): Promise<Blob> {
  const response = await fetch("/api/voice/speak", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: message, language }),
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.blob();
}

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
