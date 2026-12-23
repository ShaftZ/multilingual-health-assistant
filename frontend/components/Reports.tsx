"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { Report, REPORT_LABELS, ReportInfo } from "../lib/report";
import { errorText, Language, Text } from "../lib/text";
import ReportView, { formatDay } from "./ReportView";

type Props = { text: Text; language: Language; onSignedOut: () => void };

const PERIODS = [7, 30, 90];

function localDay(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export default function Reports({ text, language, onSignedOut }: Props) {
  const [days, setDays] = useState(30);
  const [reportLanguage, setReportLanguage] = useState<Language>("de");
  const [items, setItems] = useState<ReportInfo[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<number | null>(null);

  const fail = useCallback(
    (error: unknown) => {
      const code = error instanceof ApiError ? error.status : -1;
      if (code === 401) onSignedOut();
      else setStatus(code);
    },
    [onSignedOut],
  );

  const load = useCallback(async () => setItems(await api<ReportInfo[]>("/reports")), []);

  useEffect(() => {
    load().catch(fail);
  }, [load, fail]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setStatus(null);
    setConfirming(false);
    try {
      await action();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  }

  const create = () =>
    run(async () => {
      const end = new Date();
      const start = new Date(end);
      start.setDate(start.getDate() - days + 1);
      const body = { period_start: localDay(start), period_end: localDay(end), language: reportLanguage };
      setReport(await api<Report>("/reports", "POST", body));
      await load();
    });

  const open = (id: string) => run(async () => setReport(await api<Report>(`/reports/${id}`)));

  function remove(id: string) {
    if (!confirming) return setConfirming(true);
    return run(async () => {
      await api(`/reports/${id}`, "DELETE");
      setReport(null);
      await load();
    });
  }

  return (
    <section className="reports">
      <h2>{text.report.heading}</h2>
      <div className="choices">
        {PERIODS.map((value) => (
          <button key={value} type="button" aria-pressed={days === value} onClick={() => setDays(value)}>
            {value} {text.report.days}
          </button>
        ))}
      </div>
      <label>
        {text.report.language}
        <select value={reportLanguage} onChange={(event) => setReportLanguage(event.target.value as Language)}>
          {(Object.keys(REPORT_LABELS) as Language[]).map((code) => (
            <option key={code} value={code}>
              {REPORT_LABELS[language].languages[code]}
            </option>
          ))}
        </select>
      </label>
      <button className="primary" disabled={busy} onClick={create}>
        {busy ? text.loading : text.report.create}
      </button>
      <p role="status" className="error">
        {status === null ? "" : errorText(text, status)}
      </p>
      {report && (
        <>
          <ReportView report={report} />
          <button className="primary" onClick={() => window.print()}>
            {text.report.print}
          </button>
          <a className="download" href={`/api/reports/${report.id}/pdf`} download>
            {text.report.pdf}
          </a>
          <a className="download" href={`/api/reports/${report.id}/fhir`} download>
            {text.report.fhir}
          </a>
          <button className="secondary" onClick={() => remove(report.id)}>
            {confirming ? text.confirmRemove : text.remove}
          </button>
          <button className="secondary" onClick={() => setReport(null)}>
            {text.report.close}
          </button>
        </>
      )}
      {!report &&
        items.map((item) => (
          <button key={item.id} className="secondary" onClick={() => open(item.id)}>
            {formatDay(item.period_start, language)} – {formatDay(item.period_end, language)}
          </button>
        ))}
    </section>
  );
}
