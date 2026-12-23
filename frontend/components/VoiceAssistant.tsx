"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, HealthLog, interpretAudio, Interpretation, Measurement } from "../lib/api";
import { describe, errorText, Language, spoken, Text } from "../lib/text";
import { record, Recording, speak, stopSpeaking } from "../lib/voice";

type Props = {
  text: Text;
  language: Language;
  onSaved: () => void;
  onAlert: () => void;
  onCritical: (alertId: string) => void;
  onSignedOut: () => void;
};
type State = "idle" | "listening" | "thinking" | "confirming" | "emergency";

export default function VoiceAssistant({ text, language, onSaved, onAlert, onCritical, onSignedOut }: Props) {
  const [state, setState] = useState<State>("idle");
  const [heard, setHeard] = useState("");
  const [proposal, setProposal] = useState<Interpretation | null>(null);
  const [message, setMessage] = useState("");
  const recording = useRef<Recording | null>(null);
  const turn = useRef(0);

  function interrupt() {
    turn.current += 1;
    recording.current?.cancel();
    recording.current = null;
    stopSpeaking();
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

  function line(measurement: Measurement, format = describe) {
    if (measurement.kind !== "symptom") return format(text, measurement);
    const names = measurement.codes?.map((code) => text.voice.symptoms[code as keyof Text["voice"]["symptoms"]]);
    return names?.length ? `${names.join(", ")}: „${measurement.text}“` : describe(text, measurement);
  }

  function lines(result: Interpretation, format = describe) {
    const clock = new Intl.DateTimeFormat(language, { hour: "2-digit", minute: "2-digit" });
    const doses = result.doses.map(
      (item) => `${text.voice.takeDoses} ${clock.format(new Date(item.due_at))} ${item.name} ${item.dose}`,
    );
    return [...result.measurements.map((item) => line(item, format)), ...doses];
  }

  function notes(result: Interpretation) {
    return [
      result.rejected.length ? text.voice.rejected : "",
      result.medication_taken === false ? text.voice.notTaken : "",
      result.medication_taken && !result.doses.length ? text.voice.noDose : "",
    ].filter(Boolean);
  }

  async function save(result: Interpretation) {
    const current = interrupt();
    setState("thinking");
    try {
      const recorded_at = new Date().toISOString();
      let critical: string | null = null;
      for (const measurement of result.measurements) {
        const saved = await api<HealthLog>("/health-logs", "POST", { recorded_at, measurement });
        critical = saved.alert_id ?? critical;
      }
      for (const dose of result.doses) await api(`/reminders/${dose.id}`, "POST", { status: "taken" });
      if (current !== turn.current) return;
      onSaved();
      if (!critical) return finish([text.saved, ...notes(result)].join(" "));
      setProposal(null);
      setState("idle");
      setMessage([text.saved, ...notes(result)].join(" "));
      onCritical(critical);
    } catch (error) {
      onSaved();
      fail(error);
    }
  }

  async function awaitAnswer(result: Interpretation, current: number) {
    const question = result.doubts.length ? text.voice.check : text.voice.confirm;
    await speak([...lines(result, spoken), ...notes(result), question].join(". "), language);
    if (current !== turn.current || result.doubts.length) return;
    const audio = await listen(current);
    if (current !== turn.current || !audio) return;
    const answer = await interpretAudio(audio, "confirmation");
    if (current !== turn.current) return;
    if (answer.intent === "emergency") alarm(answer.transcript);
    else if (answer.intent === "confirm") await save(result);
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
      if (result.intent !== "measurement") return finish(notes(result).join(" ") || text.voice.unclear);
      setProposal(result);
      setState("confirming");
      await awaitAnswer(result, current);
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
          {lines(proposal).map((item) => (
            <strong key={item}>{item}</strong>
          ))}
          {notes(proposal).map((item) => (
            <p key={item}>{item}</p>
          ))}
          <p className={proposal.doubts.length ? "error" : ""}>
            {proposal.doubts.length ? text.voice.check : text.voice.confirm}
          </p>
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
