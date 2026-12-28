import { useState } from "react";

import { post } from "../api.js";
import ConfirmDialog from "../components/ConfirmDialog.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import FactorBreakdown from "../components/FactorBreakdown.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { formatDate, number } from "../format.js";
import { useAction, useApi, useAreaNames } from "../hooks.js";

export default function Campaigns() {
  const { data, error, reload } = useApi("/campaigns");
  const metrics = useApi("/model/metrics");
  const noModel = metrics.data && !metrics.data.campaign?.current_version;
  const areaNames = useAreaNames();
  const action = useAction();
  const [generated, setGenerated] = useState(false);
  const groups = Object.groupBy(data?.items || [], (rec) => `${rec.week} ${rec.blood_type}`);

  async function send(path, body) {
    const done = await action.run(() => post(path, body));
    reload();
    return done;
  }

  return (
    <>
      <div className="title-row">
        <h1>Donation campaigns</h1>
        <button
          disabled={action.busy}
          onClick={async () => setGenerated(Boolean(await send("/campaigns/generate")))}
        >
          Calculate again
        </button>
      </div>
      <p>
        Places and times where a campaign could bring the blood types that may run short. You
        decide. Nothing is planned automatically.
      </p>
      <ErrorBanner error={action.error || error} />
      {noModel ? <p className="notice">No campaign model is trained yet.</p> : null}
      {data && !data.items.length && !noModel ? (
        <p className="empty">
          {generated
            ? "No campaign is recommended for next week. Either no shortage is expected, or no area has enough eligible donors of the types that are short."
            : 'There are no recommendations yet. Choose "Calculate again" to look for next week.'}
        </p>
      ) : null}
      {Object.entries(groups).map(([key, items]) => (
        <section key={key}>
          <h2>
            {items[0].blood_type}, week {items[0].week.slice(-2)}
          </h2>
          <ul className="cards">
            {items.map((rec) => (
              <Recommendation
                key={rec.rec_id}
                rec={rec}
                areaName={areaNames[rec.area_id] || rec.area_id}
                busy={action.busy}
                send={send}
              />
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}

function Recommendation({ rec, areaName, busy, send }) {
  const [question, setQuestion] = useState(null); // "accept" or "result"
  const [input, setInput] = useState("");
  const path = `/campaigns/${encodeURIComponent(rec.rec_id)}`;

  async function confirm() {
    if (question === "accept") {
      await send(`${path}/decision`, { decision: "accept", location: input.trim() || null });
    } else {
      await send(`${path}/result`, { actual_donations: Number(input) });
    }
    setQuestion(null);
    setInput("");
  }

  return (
    <li className="card">
      <div className="title-row">
        <h3>
          {areaName}, {formatDate(rec.suggested_date)} at {rec.suggested_time}
        </h3>
        <StatusBadge status={rec.status} />
      </div>
      <p>{rec.reason}</p>
      <p>
        <strong>About {number(rec.expected_donors)} donations expected.</strong>{" "}
        {rec.actual_donations != null ? `${rec.actual_donations} people donated. ` : ""}
        {rec.location ? `Place: ${rec.location}. ` : ""}
        <span className="badge">
          {rec.method === "m2_model" ? "Ranked by model" : "Ranked by rules"}
        </span>
      </p>
      <details>
        <summary>Compare with the rule score (not used for the ranking)</summary>
        <FactorBreakdown factors={rec.factors} score={rec.rule_score} />
      </details>
      <div className="actions">
        {rec.status === "proposed" ? (
          <>
            <button disabled={busy} onClick={() => setQuestion("accept")}>
              Accept
            </button>
            <button
              className="quiet"
              disabled={busy}
              onClick={() => send(`${path}/decision`, { decision: "reject" })}
            >
              Reject
            </button>
          </>
        ) : null}
        {rec.status === "accepted" ? (
          <button disabled={busy} onClick={() => setQuestion("result")}>
            Record result
          </button>
        ) : null}
      </div>
      {question ? (
        <ConfirmDialog
          title={question === "accept" ? "Accept this campaign?" : "How many people donated?"}
          confirmText={question === "accept" ? "Accept" : "Save result"}
          busy={busy}
          onConfirm={confirm}
          onClose={() => setQuestion(null)}
        >
          {question === "accept" ? (
            <label>
              Place (optional)
              <input
                value={input}
                maxLength={120}
                onChange={(event) => setInput(event.target.value)}
              />
            </label>
          ) : (
            <label>
              Number of donations
              <input
                type="number"
                min="0"
                max="1000"
                required
                value={input}
                onChange={(event) => setInput(event.target.value)}
              />
            </label>
          )}
        </ConfirmDialog>
      ) : null}
    </li>
  );
}
