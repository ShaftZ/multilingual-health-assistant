import type { Measurement } from "../lib/api";
import { Report, REPORT_LABELS } from "../lib/report";

export function formatDay(value: string, language: string): string {
  return new Intl.DateTimeFormat(language, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value));
}

export default function ReportView({ report }: { report: Report }) {
  const content = report.content;
  const labels = REPORT_LABELS[content.language];
  const moment = new Intl.DateTimeFormat(content.language, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: content.timezone,
  });
  const summary = [
    [labels.systolic, content.pressure?.count, content.pressure?.systolic],
    [labels.diastolic, content.pressure?.count, content.pressure?.diastolic],
    [labels.pulse, undefined, content.pressure?.pulse],
    [labels.fasting, content.glucose_fasting?.count, content.glucose_fasting?.mg_dl],
    [labels.other, content.glucose_other?.count, content.glucose_other?.mg_dl],
  ] as const;

  function describe(item: Measurement) {
    if (item.kind === "blood_pressure") {
      return `${labels.pressure} ${item.systolic}/${item.diastolic}${item.pulse ? `, ${labels.pulse} ${item.pulse}` : ""}`;
    }
    if (item.kind === "blood_glucose") {
      return `${labels.glucose} ${item.mg_dl} mg/dl${item.fasting ? ` (${labels.fastingShort})` : ""}`;
    }
    return `${labels.symptom}: ${item.text}`;
  }

  return (
    <article className="report" lang={content.language}>
      <h2>{labels.title}</h2>
      <p>
        <strong>
          {labels.patient}: {content.patient_name}
        </strong>
      </p>
      {content.birth_date && (
        <p>
          {labels.birth}: {formatDay(content.birth_date, content.language)}
        </p>
      )}
      <p>
        {labels.period}: {formatDay(report.period_start, content.language)} –{" "}
        {formatDay(report.period_end, content.language)}
      </p>
      <p>
        {labels.generated}: {moment.format(new Date(content.generated_at))}
      </p>
      <p className="disclaimer">{labels.disclaimer}</p>

      <h3>{labels.summary}</h3>
      {summary.some(([, , spread]) => spread) ? (
        <table>
          <thead>
            <tr>
              <th>{labels.value}</th>
              <th>{labels.count}</th>
              <th>{labels.average}</th>
              <th>{labels.range}</th>
            </tr>
          </thead>
          <tbody>
            {summary.map(
              ([name, count, spread]) =>
                spread && (
                  <tr key={name}>
                    <td>{name}</td>
                    <td>{count ?? ""}</td>
                    <td>{spread.average}</td>
                    <td>
                      {spread.minimum} – {spread.maximum}
                    </td>
                  </tr>
                ),
            )}
          </tbody>
        </table>
      ) : (
        <p>{labels.none}</p>
      )}

      <h3>{labels.medications}</h3>
      {content.medications.length === 0 && <p>{labels.none}</p>}
      {content.medications.map((item, index) => (
        <p key={index}>
          {item.name} · {item.dose} · {item.reminder_times.map((time) => time.slice(0, 5)).join(", ")}
          {item.instructions && ` · ${item.instructions}`}
        </p>
      ))}

      <h3>{labels.readings}</h3>
      {content.readings.length === 0 ? (
        <p>{labels.none}</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>{labels.time}</th>
              <th>{labels.entry}</th>
            </tr>
          </thead>
          <tbody>
            {content.readings.map((item, index) => (
              <tr key={index}>
                <td>{moment.format(new Date(item.recorded_at))}</td>
                <td>{describe(item.measurement)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="disclaimer">
        {labels.original} {labels.languages[content.patient_language]}
      </p>
    </article>
  );
}
