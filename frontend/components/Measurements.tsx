"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, ApiError, HealthLog, Measurement } from "../lib/api";
import { describe, errorText, Language, Text } from "../lib/text";

type Props = {
  text: Text;
  language: Language;
  revision: number;
  onCritical: (alertId: string) => void;
  onSignedOut: () => void;
};
type Kind = Measurement["kind"];

const KINDS: [Kind, "pressure" | "glucose" | "symptom"][] = [
  ["blood_pressure", "pressure"],
  ["blood_glucose", "glucose"],
  ["symptom", "symptom"],
];

function read(kind: Kind, form: FormData): Measurement {
  if (kind === "blood_pressure") {
    const pulse = form.get("pulse");
    return {
      kind,
      systolic: Number(form.get("systolic")),
      diastolic: Number(form.get("diastolic")),
      pulse: pulse ? Number(pulse) : null,
    };
  }
  if (kind === "blood_glucose") {
    return { kind, mg_dl: Number(form.get("mg_dl")), fasting: form.get("fasting") === "on" };
  }
  return { kind, text: String(form.get("text")).trim() };
}

function NumberField({ label, name, min, max, optional }: {
  label: string;
  name: string;
  min: number;
  max: number;
  optional?: boolean;
}) {
  return (
    <label>
      {label}
      <input name={name} type="number" inputMode="numeric" min={min} max={max} required={!optional} />
    </label>
  );
}

export default function Measurements({ text, language, revision, onCritical, onSignedOut }: Props) {
  const [kind, setKind] = useState<Kind>("blood_pressure");
  const [logs, setLogs] = useState<HealthLog[] | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ saved: true } | { status: number } | null>(null);

  const fail = useCallback(
    (error: unknown) => {
      const status = error instanceof ApiError ? error.status : -1;
      if (status === 401) onSignedOut();
      else setNotice({ status });
    },
    [onSignedOut],
  );

  const load = useCallback(async () => {
    setLogs(await api<HealthLog[]>("/health-logs?limit=20"));
  }, []);

  useEffect(() => {
    load().catch(fail);
  }, [load, fail, revision]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setNotice(null);
    try {
      const measurement = read(kind, new FormData(form));
      const body = { recorded_at: new Date().toISOString(), measurement };
      const saved = await api<HealthLog>("/health-logs", "POST", body);
      if (saved.alert_id) onCritical(saved.alert_id);
      form.reset();
      setNotice({ saved: true });
      await load();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (confirming !== id) {
      setConfirming(id);
      return;
    }
    try {
      await api(`/health-logs/${id}`, "DELETE");
      setConfirming(null);
      setNotice(null);
      await load();
    } catch (error) {
      fail(error);
    }
  }

  const dates = new Intl.DateTimeFormat(language, { dateStyle: "medium", timeStyle: "short" });

  return (
    <>
      <section>
        <h2>{text.newMeasurement}</h2>
        <div className="choices">
          {KINDS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={kind === value}
              onClick={() => {
                setKind(value);
                setNotice(null);
              }}
            >
              {text[label]}
            </button>
          ))}
        </div>
        <form key={kind} onSubmit={save}>
          {kind === "blood_pressure" && (
            <>
              <NumberField label={text.systolic} name="systolic" min={40} max={300} />
              <NumberField label={text.diastolic} name="diastolic" min={20} max={200} />
              <NumberField label={text.pulse} name="pulse" min={20} max={300} optional />
            </>
          )}
          {kind === "blood_glucose" && (
            <>
              <NumberField label={text.mgdl} name="mg_dl" min={10} max={1000} />
              <label className="check">
                <input type="checkbox" name="fasting" />
                {text.fasting}
              </label>
            </>
          )}
          {kind === "symptom" && (
            <label>
              {text.note}
              <textarea name="text" rows={4} maxLength={4000} required />
            </label>
          )}
          <button className="primary" disabled={busy}>
            {busy ? text.loading : text.save}
          </button>
        </form>
        <p role="status" className={notice && "status" in notice ? "error" : "success"}>
          {notice === null ? "" : "saved" in notice ? text.saved : errorText(text, notice.status)}
        </p>
      </section>
      <section>
        <h2>{text.history}</h2>
        {logs === null && <p>{text.loading}</p>}
        {logs?.length === 0 && <p>{text.empty}</p>}
        <ul>
          {logs?.map((log) => (
            <li key={log.id}>
              <time dateTime={log.recorded_at}>{dates.format(new Date(log.recorded_at))}</time>
              <strong>{describe(text, log.measurement)}</strong>
              <button className="secondary" onClick={() => remove(log.id)}>
                {confirming === log.id ? text.confirmRemove : text.remove}
              </button>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
