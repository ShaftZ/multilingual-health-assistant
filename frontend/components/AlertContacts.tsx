"use client";

import { useEffect, useRef, useState } from "react";
import { Alert, api, ApiError, Contact } from "../lib/api";
import { Language, Text } from "../lib/text";
import { speak } from "../lib/voice";

type Props = {
  text: Text;
  language: Language;
  contacts: Contact[];
  request: number;
  critical: string | null;
  onSignedOut: () => void;
};

const POLL_MS = 2000;
const POLLS = 15;

export default function AlertContacts({ text, language, contacts, request, critical, onSignedOut }: Props) {
  const [asking, setAsking] = useState(false);
  const [alert, setAlert] = useState<Alert | null>(null);
  const [problem, setProblem] = useState("");
  const [waiting, setWaiting] = useState(false);
  const sending = useRef(false);
  const handled = useRef(request);
  const followed = useRef<string | null>(null);
  const section = useRef<HTMLElement>(null);

  function failed(error: unknown) {
    const code = error instanceof ApiError ? error.status : -1;
    if (code === 401) return onSignedOut();
    const outcome = code === 409 ? text.alert.noContacts : text.alert.nobody;
    setProblem(outcome);
    void speak(outcome, language);
  }

  async function follow(first: Alert, introduction = "") {
    let current = first;
    setAlert(current);
    for (let poll = 0; poll < POLLS && current.deliveries.some((d) => d.status === "pending"); poll++) {
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
      current = await api<Alert>(`/alerts/${current.id}`);
      setAlert(current);
    }
    const reached = current.deliveries.some((d) => d.status === "sent");
    const outcome = reached ? text.alert.reached : text.alert.nobody;
    setProblem(reached ? "" : outcome);
    void speak([introduction, outcome].filter(Boolean).join(" "), language);
  }

  async function send() {
    if (sending.current) return;
    sending.current = true;
    setAsking(false);
    setProblem("");
    setWaiting(true);
    try {
      await follow(await api<Alert>("/alerts", "POST"));
    } catch (error) {
      failed(error);
    } finally {
      sending.current = false;
      setWaiting(false);
    }
  }

  useEffect(() => {
    if (!critical || critical === followed.current) return;
    followed.current = critical;
    setProblem("");
    section.current?.scrollIntoView({ block: "start" });
    void speak(text.alert.critical, language);
    api<Alert>(`/alerts/${critical}`)
      .then((found) => follow(found, text.alert.critical))
      .catch(failed);
  });

  useEffect(() => {
    if (request === handled.current) return;
    handled.current = request;
    void send();
  });

  return (
    <section className="alerting" ref={section}>
      {critical && (
        <div className="alarm" role="alert">
          <strong>{text.alert.critical}</strong>
          <a className="emergency" href="tel:112">
            {text.emergency}
          </a>
        </div>
      )}
      {asking ? (
        <div className="alarm" role="alertdialog" aria-label={text.alert.question}>
          <strong>{text.alert.question}</strong>
          <button className="emergency" onClick={send}>
            {text.alert.yes}
          </button>
          <button className="secondary" onClick={() => setAsking(false)}>
            {text.alert.no}
          </button>
        </div>
      ) : (
        <button className="notify" disabled={waiting} onClick={() => setAsking(true)}>
          {waiting ? text.alert.status.pending : text.alert.notify}
        </button>
      )}
      <div role="alert">
        {problem && <p className="error">{problem}</p>}
        {alert?.deliveries.map((delivery, index) => (
          <p key={index}>
            <strong>{delivery.name}:</strong> {text.alert.status[delivery.status]}
          </p>
        ))}
      </div>
      {(alert || problem) &&
        contacts.map((contact) => (
          <a key={contact.id} className="call" href={`tel:${contact.details.phone.replace(/[^+0-9]/g, "")}`}>
            {text.alert.call} {contact.details.name}
          </a>
        ))}
    </section>
  );
}
