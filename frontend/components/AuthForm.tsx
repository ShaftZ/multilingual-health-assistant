"use client";

import { FormEvent, useState } from "react";
import { api, ApiError } from "../lib/api";
import { errorText, Language, POLICY_VERSION, Text } from "../lib/text";

type Props = { text: Text; language: Language; onSignedIn: () => Promise<void> };

export default function AuthForm({ text, language, onSignedIn }: Props) {
  const [registering, setRegistering] = useState(false);
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<number | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = form.get("email");
    const password = form.get("password");
    setBusy(true);
    setStatus(null);
    try {
      if (registering) {
        await api("/auth/register", "POST", {
          email,
          password,
          full_name: form.get("full_name"),
          language,
          accept_health_data_processing: form.get("consent") === "on",
          policy_version: POLICY_VERSION,
        });
      } else {
        await api("/auth/login", "POST", { email, password });
      }
      await onSignedIn();
    } catch (error) {
      setStatus(error instanceof ApiError ? error.status : -1);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>{registering ? text.register : text.login}</h2>
      <form onSubmit={submit}>
        {registering && (
          <label>
            {text.fullName}
            <input name="full_name" autoComplete="name" required maxLength={200} />
          </label>
        )}
        <label>
          {text.email}
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          {text.password}
          <input
            name="password"
            type={visible ? "text" : "password"}
            autoComplete={registering ? "new-password" : "current-password"}
            minLength={registering ? 10 : undefined}
            maxLength={128}
            required
          />
          {registering && <small>{text.passwordHint}</small>}
        </label>
        <label className="check">
          <input type="checkbox" checked={visible} onChange={(event) => setVisible(event.target.checked)} />
          {text.showPassword}
        </label>
        {registering && (
          <label className="check">
            <input type="checkbox" name="consent" required />
            {text.consent}
          </label>
        )}
        <p role="alert" className="error">
          {status === null ? "" : errorText(text, status)}
        </p>
        <button className="primary" disabled={busy}>
          {busy ? text.loading : registering ? text.register : text.login}
        </button>
      </form>
      <button
        className="secondary"
        onClick={() => {
          setRegistering(!registering);
          setStatus(null);
        }}
      >
        {registering ? text.login : text.register}
      </button>
    </section>
  );
}
