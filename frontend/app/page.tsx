"use client";

import { useCallback, useEffect, useState } from "react";
import AlertContacts from "../components/AlertContacts";
import AuthForm from "../components/AuthForm";
import Contacts from "../components/Contacts";
import Measurements from "../components/Measurements";
import MyData from "../components/MyData";
import Medications from "../components/Medications";
import Reports from "../components/Reports";
import VoiceAssistant from "../components/VoiceAssistant";
import { api, Contact } from "../lib/api";
import { disableNotifications } from "../lib/push";
import { Language, TEXT } from "../lib/text";

export default function Home() {
  const [language, setLanguage] = useState<Language>("de");
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  const [revision, setRevision] = useState(0);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [alertRequest, setAlertRequest] = useState(0);
  const [timeZone, setTimeZone] = useState("Europe/Berlin");
  const [critical, setCritical] = useState<string | null>(null);
  const text = TEXT[language];

  const loadContacts = useCallback(async () => setContacts(await api<Contact[]>("/emergency-contacts")), []);

  const loadUser = useCallback(async () => {
    const user = await api<{ language: Language; timezone: string }>("/me");
    setTimeZone(user.timezone);
    setLanguage(user.language);
    await loadContacts();
    setSignedIn(true);
  }, [loadContacts]);

  const signOut = useCallback(() => {
    setSignedIn(false);
    setCritical(null);
  }, []);

  useEffect(() => {
    loadUser().catch(signOut);
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
  }, [loadUser, signOut]);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  return (
    <main>
      <nav aria-label="Sprache / Dil / Language">
        {(Object.keys(TEXT) as Language[]).map((code) => (
          <button key={code} aria-pressed={code === language} onClick={() => setLanguage(code)}>
            {code.toUpperCase()}
          </button>
        ))}
      </nav>
      <h1 lang={language}>{text.title}</h1>
      <p className="demo" role="note">
        {text.demo}
      </p>
      {signedIn === null && <p>{text.loading}</p>}
      {signedIn === false && <AuthForm text={text} language={language} onSignedIn={loadUser} />}
      {signedIn && (
        <>
          <VoiceAssistant
            key={language}
            text={text}
            language={language}
            onSaved={() => setRevision((value) => value + 1)}
            onAlert={() => setAlertRequest((value) => value + 1)}
            onCritical={setCritical}
            onSignedOut={signOut}
          />
          <AlertContacts
            text={text}
            language={language}
            contacts={contacts}
            request={alertRequest}
            critical={critical}
            onSignedOut={signOut}
          />
          <Medications text={text} language={language} timeZone={timeZone} onSignedOut={signOut} />
          <Measurements
            text={text}
            language={language}
            revision={revision}
            onCritical={setCritical}
            onSignedOut={signOut}
          />
          <Reports text={text} language={language} onSignedOut={signOut} />
          <Contacts text={text} contacts={contacts} onChanged={loadContacts} onSignedOut={signOut} />
          <MyData text={text} onSignedOut={signOut} />
          <button className="secondary" onClick={async () => {
              await disableNotifications().catch(() => undefined);
              await api("/auth/logout", "POST");
              signOut();
            }}>
            {text.logout}
          </button>
        </>
      )}
      <div className="hotlines">
        <a className="emergency" href="tel:112">
          {text.emergency}
        </a>
        <a className="oncall" href="tel:116117" lang={language}>
          <span>{text.onCall}</span>
          <strong>116 117</strong>
        </a>
      </div>
    </main>
  );
}
