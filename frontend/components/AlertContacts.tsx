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
  onSignedOut: () => void;
};

const POLL_MS = 2000;
const POLLS = 15;

export default function AlertContacts({ text, language, contacts, request, onSignedOut }: Props) {
  const [asking, setAsking] = useState(false);
  const [alert, setAlert] = useState<Alert | null>(null);
  const [problem, setProblem] = useState("");
  const [waiting, setWaiting] = useState(false);
  const sending = useRef(false);
  const handled = useRef(request);

  async function send() {
    if (sending.current) return;
    sending.current = true;
    setAsking(false);
    setProblem("");
    setWaiting(true);
    try {
      let current = await api<Alert>("/alerts", "POST");
      setAlert(current);
      for (let poll = 0; poll < POLLS && current.deliveries.some((d) => d.status === "pending"); poll++) {
        await new Promise((resolve) => setTimeout(resolve, POLL_MS));
        current = await api<Alert>(`/alerts/${current.id}`);
        setAlert(current);
      }
      const reached = current.deliveries.some((d) => d.status === "sent");
      const outcome = reached ? text.alert.reached : text.alert.nobody;
      setProblem(reached ? "" : outcome);
      void speak(outcome, language);
    } catch (error) {
      const code = error instanceof ApiError ? error.status : -1;
      if (code === 401) return onSignedOut();
      const outcome = code === 409 ? text.alert.noContacts : text.alert.nobody;
      setProblem(outcome);
      void speak(outcome, language);
    } finally {
      sending.current = false;
      setWaiting(false);
    }
  }

  useEffect(() => {
    if (request === handled.current) return;
    handled.current = request;
    void send();
  });

  return (
    <section className="alerting">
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
