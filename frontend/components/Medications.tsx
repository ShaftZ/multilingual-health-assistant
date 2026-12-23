"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, Medication, Reminder } from "../lib/api";
import { disableNotifications, enableNotifications, notificationsEnabled } from "../lib/push";
import { errorText, Language, Text } from "../lib/text";
import { speak } from "../lib/voice";

type Props = { text: Text; language: Language; timeZone: string; onSignedOut: () => void };

const REFRESH_MS = 30000;
const SECOND_AFTER_MS = 15 * 60000;

function today(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export default function Medications({ text, language, timeZone, onSignedOut }: Props) {
  const [medications, setMedications] = useState<Medication[]>([]);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [slots, setSlots] = useState(1);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [status, setStatus] = useState<number | null>(null);
  const [notifications, setNotifications] = useState<"off" | "on" | "unavailable">("off");

  const announced = useRef(new Set<string>());

  useEffect(() => {
    let again = false;
    let fresh = false;
    for (const item of reminders.filter((reminder) => reminder.state === "due")) {
      const second = Date.now() - Date.parse(item.due_at) >= SECOND_AFTER_MS;
      const key = `${item.id}:${second}`;
      if (announced.current.has(key)) continue;
      announced.current.add(key);
      again ||= second;
      fresh = true;
    }
    if (fresh) void speak(again ? text.medication.spokenAgain : text.medication.spoken, language);
  }, [reminders, text, language]);

  const fail = useCallback(
    (error: unknown) => {
      const code = error instanceof ApiError ? error.status : -1;
      if (code === 401) onSignedOut();
      else setStatus(code);
    },
    [onSignedOut],
  );

  const load = useCallback(async () => {
    setMedications(await api<Medication[]>("/medications"));
    setReminders(await api<Reminder[]>("/reminders/today"));
  }, []);

  useEffect(() => {
    load().catch(fail);
    notificationsEnabled().then((on) => setNotifications(on ? "on" : "off"));
    const timer = setInterval(() => load().catch(fail), REFRESH_MS);
    return () => clearInterval(timer);
  }, [load, fail]);

  async function run(action: () => Promise<unknown>) {
    setStatus(null);
    try {
      await action();
      await load();
      return true;
    } catch (error) {
      fail(error);
      return false;
    }
  }

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const body = {
      details: { name: String(data.get("name")), dose: String(data.get("dose")) },
      reminder_times: [...new Set(data.getAll("time").map(String))],
      starts_on: today(),
    };
    if (await run(() => api("/medications", "POST", body))) {
      form.reset();
      setSlots(1);
    }
  }

  function remove(id: string) {
    if (confirming !== id) return setConfirming(id);
    setConfirming(null);
    return run(() => api(`/medications/${id}`, "DELETE"));
  }

  async function toggleNotifications() {
    try {
      if (notifications === "on") {
        await disableNotifications();
        setNotifications("off");
      } else {
        setNotifications((await enableNotifications()) ? "on" : "unavailable");
      }
    } catch {
      setNotifications("unavailable");
    }
  }

  const clock = new Intl.DateTimeFormat(language, { hour: "2-digit", minute: "2-digit", timeZone });

  return (
    <section>
      <h2>{text.medication.today}</h2>
      <small>
        {text.medication.zone} {timeZone}
      </small>
      {reminders.length === 0 && <p>{text.medication.nothingToday}</p>}
      <ul>
        {reminders.map((item) => (
          <li key={item.id} className={`dose ${item.state}`}>
            <strong>
              {clock.format(new Date(item.due_at))} · {item.name} · {item.dose}
            </strong>
            <span>{text.medication.state[item.state]}</span>
            {item.state !== "taken" && item.state !== "upcoming" && (
              <button
                className="primary"
                onClick={() => run(() => api(`/reminders/${item.id}`, "POST", { status: "taken" }))}
              >
                {text.medication.take}
              </button>
            )}
            {(item.state === "due" || item.state === "missed") && (
              <button
                className="secondary"
                onClick={() => run(() => api(`/reminders/${item.id}`, "POST", { status: "skipped" }))}
              >
                {text.medication.skip}
              </button>
            )}
          </li>
        ))}
      </ul>
      <button className="secondary" onClick={toggleNotifications}>
        {notifications === "on" ? text.medication.notifyOff : text.medication.notifyOn}
      </button>
      <p role="status">{notifications === "unavailable" ? text.medication.notifyFailed : ""}</p>

      <h2>{text.medication.heading}</h2>
      <ul>
        {medications.map((item) => (
          <li key={item.id}>
            <strong>
              {item.details.name} · {item.details.dose}
            </strong>
            <span>{item.reminder_times.map((value) => value.slice(0, 5)).join(", ")}</span>
            <button className="secondary" onClick={() => remove(item.id)}>
              {confirming === item.id ? text.confirmRemove : text.remove}
            </button>
          </li>
        ))}
      </ul>
      <form onSubmit={add}>
        <label>
          {text.medication.name}
          <input name="name" required />
        </label>
        <label>
          {text.medication.dose}
          <input name="dose" required />
        </label>
        {Array.from({ length: slots }, (_, index) => (
          <label key={index}>
            {text.medication.time} {slots > 1 ? index + 1 : ""}
            <input name="time" type="time" required />
          </label>
        ))}
        {slots < 4 && (
          <button type="button" className="secondary" onClick={() => setSlots(slots + 1)}>
            {text.medication.addTime}
          </button>
        )}
        <button className="primary">{text.medication.add}</button>
      </form>
      <p role="alert" className="error">
        {status === null ? "" : errorText(text, status)}
      </p>
    </section>
  );
}
