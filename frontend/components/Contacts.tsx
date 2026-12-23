"use client";

import { FormEvent, useState } from "react";
import { api, ApiError, Contact } from "../lib/api";
import { errorText, Text } from "../lib/text";

type Props = { text: Text; contacts: Contact[]; onChanged: () => Promise<void>; onSignedOut: () => void };

export default function Contacts({ text, contacts, onChanged, onSignedOut }: Props) {
  const [confirming, setConfirming] = useState<string | null>(null);
  const [status, setStatus] = useState<number | null>(null);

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
            <span>{contact.details.phone}</span>
            <button className="secondary" onClick={() => remove(contact.id)}>
              {confirming === contact.id ? text.confirmRemove : text.remove}
            </button>
          </li>
        ))}
      </ul>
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
        <button className="primary">{text.contacts.add}</button>
      </form>
      <p role="alert" className="error">
        {status === null ? "" : errorText(text, status)}
      </p>
    </section>
  );
}
