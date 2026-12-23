import { synthesize } from "./api";
import type { Language } from "./text";

const SILENCE_MS = 1500;
const NO_SPEECH_MS = 8000;
const MAX_MS = 25000;
const LOUDNESS = 0.02;

export type Recording = { audio: Promise<Blob | null>; stop: () => void; cancel: () => void };

export async function record(): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const context = new AudioContext();
  await context.resume();
  const analyser = context.createAnalyser();
  context.createMediaStreamSource(stream).connect(analyser);
  const recorder = new MediaRecorder(stream);
  const samples = new Float32Array(analyser.fftSize);
  const chunks: Blob[] = [];
  const startedAt = Date.now();
  let lastSound = 0;
  let cancelled = false;

  const stop = () => {
    if (recorder.state !== "inactive") recorder.stop();
  };

  const timer = setInterval(() => {
    analyser.getFloatTimeDomainData(samples);
    const loudness = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
    const now = Date.now();
    if (loudness > LOUDNESS) lastSound = now;
    const silent = lastSound ? now - lastSound > SILENCE_MS : now - startedAt > NO_SPEECH_MS;
    if (silent || now - startedAt > MAX_MS) stop();
  }, 100);

  const audio = new Promise<Blob | null>((resolve) => {
    recorder.ondataavailable = (event) => chunks.push(event.data);
    recorder.onstop = () => {
      clearInterval(timer);
      stream.getTracks().forEach((track) => track.stop());
      context.close();
      resolve(cancelled || !lastSound ? null : new Blob(chunks, { type: recorder.mimeType }));
    };
  });
  recorder.start();

  return {
    audio,
    stop,
    cancel: () => {
      cancelled = true;
      stop();
    },
  };
}

let player: HTMLAudioElement | null = null;
let request = 0;

export function stopSpeaking(): void {
  request += 1;
  player?.pause();
  player?.dispatchEvent(new Event("ended"));
  player = null;
  window.speechSynthesis?.cancel();
}

export async function speak(message: string, language: Language): Promise<void> {
  stopSpeaking();
  const current = request;
  try {
    const audio = await synthesize(message.slice(0, 600), language);
    if (current !== request) return;
    const url = URL.createObjectURL(audio);
    const element = new Audio(url);
    player = element;
    try {
      await new Promise<void>((resolve, reject) => {
        element.onended = () => resolve();
        element.onerror = () => reject();
        element.play().catch(reject);
      });
    } finally {
      URL.revokeObjectURL(url);
    }
  } catch {
    if (current === request) await speakOnDevice(message, language);
  }
}

function speakOnDevice(message: string, language: Language): Promise<void> {
  const voice = window.speechSynthesis
    ?.getVoices()
    .find((item) => item.localService && item.lang.toLowerCase().startsWith(language));
  if (!voice) return Promise.resolve();
  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(message);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.9;
    const timeout = setTimeout(resolve, 2000 + message.length * 100);
    utterance.onend = utterance.onerror = () => {
      clearTimeout(timeout);
      resolve();
    };
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  });
}
