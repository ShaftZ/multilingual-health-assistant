"use client";

import { FormEvent, useEffect, useState } from "react";
import { api, ApiError, Contact } from "../lib/api";
import { errorText, POLICY_VERSION, Text } from "../lib/text";

type Props = { text: Text; contacts: Contact[]; onChanged: () => Promise<void>; onSignedOut: () => void };

export default function Contacts({ text, contacts, onChanged, onSignedOut }: Props) {
  const [confirming, setConfirming] = useState<string | null>(null);
  const [status, setStatus] = useState<number | null>(null);
  const [sharing, setSharing] = useState(false);

  useEffect(() => {
    api<{ enabled: boolean }>("/me/sharing").then((value) => setSharing(value.enabled)).catch(() => undefined);
  }, []);

  async function share(enabled: boolean) {
    const body = { accept_health_data_processing: true, policy_version: POLICY_VERSION };
    const done = await run(() => (enabled ? api("/me/sharing", "POST", body) : api("/me/sharing", "DELETE")));
    if (done) setSharing(enabled);
  }

  async function run(action: () => Promise<unknown>) {
    setStatus(null);
    try {
      await action();
      await onChanged();
      return true;
    } catch (error) {
      const code = error instanceof ApiError ? error.status : -1;
      if (code === 401) onSignedOut();
      else setStatus(code);
      return false;
    }
  }

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const details = {
      name: String(data.get("name")),
      phone: String(data.get("phone")).trim(),
      relation: String(data.get("relation")),
      email: String(data.get("email")).trim(),
      telegram_chat_id: String(data.get("telegram")).trim(),
    };
    const priority = Math.min(contacts.length + 1, 10);
    if (await run(() => api("/emergency-contacts", "POST", { details, priority }))) form.reset();
  }

  function remove(id: string) {
    if (confirming !== id) return setConfirming(id);
    setConfirming(null);
    return run(() => api(`/emergency-contacts/${id}`, "DELETE"));
  }

  return (
    <section>
      <h2>{text.contacts.heading}</h2>
      <ul>
        {contacts.map((contact) => (
          <li key={contact.id}>
            <strong>
              {contact.details.name} ({contact.details.relation})
            </strong>
            <span>
              {[contact.details.phone, contact.details.email, contact.details.telegram_chat_id && "Telegram"]
                .filter(Boolean)
                .join(" · ")}
            </span>
            <button className="secondary" onClick={() => remove(contact.id)}>
              {confirming === contact.id ? text.confirmRemove : text.remove}
            </button>
          </li>
        ))}
      </ul>
      <label className="check">
        <input type="checkbox" checked={sharing} onChange={(event) => share(event.target.checked)} />
        <span>{text.contacts.share}</span>
      </label>
      <form onSubmit={add}>
        <label>
          {text.contacts.name}
          <input name="name" required />
        </label>
        <label>
          {text.contacts.phone}
          <input name="phone" type="tel" pattern="\+?[0-9][0-9 \(\)\/\-]{4,24}" required />
        </label>
        <label>
          {text.contacts.relation}
          <input name="relation" required />
        </label>
        <label>
          {text.contacts.email}
          <input name="email" type="email" />
        </label>
        <label>
          {text.contacts.telegram}
          <input name="telegram" inputMode="numeric" pattern="\-?[0-9]{3,20}" />
        </label>
        <button className="primary">{text.contacts.add}</button>
      </form>
      <p role="alert" className="error">
        {status === null ? "" : errorText(text, status)}
      </p>
    </section>
  );
}
