"use client";

import { FormEvent, useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { errorText, POLICY_VERSION, Text } from "../lib/text";

type Props = { text: Text; onSignedOut: () => void };

export default function MyData({ text, onSignedOut }: Props) {
  const [consent, setConsent] = useState<boolean | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    api<{ enabled: boolean }>("/me/consent")
      .then((value) => setConsent(value.enabled))
      .catch(() => undefined);
  }, []);

  function failed(error: unknown) {
    const code = error instanceof ApiError ? error.status : -1;
    if (code === 401) return onSignedOut();
    setMessage(code === 403 ? text.data.wrongPassword : errorText(text, code));
  }

  async function changeConsent(enabled: boolean) {
    setMessage("");
    try {
      if (enabled) {
        const body = { accept_health_data_processing: true, policy_version: POLICY_VERSION };
        await api("/me/consent", "POST", body);
      } else {
        await api("/me/consent", "DELETE");
      }
      setConsent(enabled);
    } catch (error) {
      failed(error);
    }
  }

  async function erase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = new FormData(event.currentTarget).get("password");
    setMessage("");
    try {
      await api("/me/erase", "POST", { password });
      onSignedOut();
    } catch (error) {
      failed(error);
    }
  }

  return (
    <section>
      <h2>{text.data.heading}</h2>
      <a className="download" href="/api/me/export" download="export.json">
        {text.data.download}
      </a>
      {consent !== null && (
        <label className="check">
          <input type="checkbox" checked={consent} onChange={(event) => changeConsent(event.target.checked)} />
          <span>{text.consent}</span>
        </label>
      )}
      {consent === false && <p role="status">{text.data.withdrawn}</p>}
      {deleting ? (
        <form onSubmit={erase}>
          <p className="error">{text.data.warning}</p>
          <label>
            {text.password}
            <input name="password" type="password" autoComplete="current-password" required maxLength={128} />
          </label>
          <button className="emergency-outline">{text.data.confirm}</button>
          <button type="button" className="secondary" onClick={() => setDeleting(false)}>
            {text.data.cancel}
          </button>
        </form>
      ) : (
        <button className="secondary" onClick={() => setDeleting(true)}>
          {text.data.remove}
        </button>
      )}
      <p role="alert" className="error">
        {message}
      </p>
    </section>
  );
}
