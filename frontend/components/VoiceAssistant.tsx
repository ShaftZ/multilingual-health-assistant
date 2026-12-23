"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, interpretAudio, Measurement } from "../lib/api";
import { describe, errorText, Language, Text } from "../lib/text";
import { record, Recording, speak } from "../lib/voice";

type Props = {
  text: Text;
  language: Language;
  onSaved: () => void;
  onAlert: () => void;
  onSignedOut: () => void;
};
type State = "idle" | "listening" | "thinking" | "confirming" | "emergency";

export default function VoiceAssistant({ text, language, onSaved, onAlert, onSignedOut }: Props) {
  const [state, setState] = useState<State>("idle");
  const [heard, setHeard] = useState("");
  const [proposal, setProposal] = useState<Measurement | null>(null);
  const [message, setMessage] = useState("");
  const recording = useRef<Recording | null>(null);
  const turn = useRef(0);

  function interrupt() {
    turn.current += 1;
    recording.current?.cancel();
    recording.current = null;
    window.speechSynthesis?.cancel();
    return turn.current;
  }

  useEffect(() => {
    window.speechSynthesis?.getVoices();
    return () => void interrupt();
  }, []);

  function finish(note: string) {
    interrupt();
    setProposal(null);
    setState("idle");
    setMessage(note);
    void speak(note, language);
  }

  function fail(error: unknown) {
    const status = error instanceof ApiError ? error.status : -1;
    if (status === 401) onSignedOut();
    else if (error instanceof DOMException) finish(text.voice.noMicrophone);
    else if (status === 503) finish(text.voice.unavailable);
    else finish(errorText(text, status));
  }

  async function listen(current: number): Promise<Blob | null> {
    const active = await record();
    if (current !== turn.current) {
      active.cancel();
      return null;
    }
    recording.current = active;
    return active.audio;
  }

  async function alarm(transcript: string) {
    const current = interrupt();
    setHeard(transcript);
    setProposal(null);
    setState("emergency");
    try {
      await speak(`${text.voice.emergency} ${text.alert.question}`, language);
      if (current !== turn.current) return;
      const audio = await listen(current);
      if (current !== turn.current || !audio) return;
      const answer = await interpretAudio(audio, "alert");
      if (current === turn.current && answer.intent === "confirm") onAlert();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onSignedOut();
    }
  }

  async function save(measurement: Measurement) {
    const current = interrupt();
    setState("thinking");
    try {
      await api("/health-logs", "POST", { recorded_at: new Date().toISOString(), measurement });
      if (current !== turn.current) return;
      onSaved();
      finish(text.saved);
    } catch (error) {
      fail(error);
    }
  }

  async function awaitAnswer(measurement: Measurement, current: number) {
    await speak(`${describe(text, measurement)}. ${text.voice.confirm}`, language);
    if (current !== turn.current) return;
    const audio = await listen(current);
    if (current !== turn.current || !audio) return;
    const answer = await interpretAudio(audio, "confirmation");
    if (current !== turn.current) return;
    if (answer.intent === "emergency") alarm(answer.transcript);
    else if (answer.intent === "confirm") await save(measurement);
    else if (answer.intent === "reject") finish(text.voice.discarded);
  }

  async function start() {
    const current = interrupt();
    setHeard("");
    setMessage("");
    setProposal(null);
    setState("listening");
    try {
      const audio = await listen(current);
      if (current !== turn.current) return;
      if (!audio) return finish(text.voice.nothing);
      setState("thinking");
      const result = await interpretAudio(audio, "command");
      if (current !== turn.current) return;
      if (result.intent === "emergency") return alarm(result.transcript);
      setHeard(result.transcript);
      if (!result.measurement) return finish(text.voice.unclear);
      setProposal(result.measurement);
      setState("confirming");
      await awaitAnswer(result.measurement, current);
    } catch (error) {
      if (current === turn.current) fail(error);
    }
  }

  const busy = state === "listening" || state === "thinking";

  return (
    <section className="voice">
      <button
        className={state === "listening" ? "talk listening" : "talk"}
        disabled={state === "thinking"}
        onClick={state === "listening" ? () => recording.current?.stop() : start}
      >
        {state === "listening" ? text.voice.done : state === "thinking" ? text.loading : text.talk}
      </button>
      {!busy && state === "idle" && <small>{text.voice.example}</small>}
      {heard && (
        <p>
          {text.voice.heard} „{heard}“
        </p>
      )}
      {state === "confirming" && proposal && (
        <div className="proposal" role="alertdialog" aria-label={text.voice.confirm}>
          <strong>{describe(text, proposal)}</strong>
          <p>{text.voice.confirm}</p>
          <button className="primary" onClick={() => save(proposal)}>
            {text.voice.yes}
          </button>
          <button className="secondary" onClick={() => finish(text.voice.discarded)}>
            {text.voice.no}
          </button>
        </div>
      )}
      {state === "emergency" && (
        <div className="alarm" role="alert">
          <strong>{text.voice.emergency}</strong>
          <a className="emergency" href="tel:112">
            {text.emergency}
          </a>
          <button className="secondary" onClick={() => finish("")}>
            {text.voice.dismiss}
          </button>
        </div>
      )}
      <p role="status">{message}</p>
    </section>
  );
}
