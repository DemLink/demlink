import { post } from "../api.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import LineChart from "../components/LineChart.jsx";
import { formatDateTime, number, percent } from "../format.js";
import { useAction, useApi } from "../hooks.js";

export default function Model() {
  const metrics = useApi("/model/metrics", { every: 15_000 });
  const health = useApi("/health");
  const { busy, error, run } = useAction();
  const { data } = metrics;

  async function retrain() {
    await run(() => post("/model/retrain"));
    metrics.reload();
  }

  return (
    <>
      <div className="title-row">
        <h1>Models</h1>
        {health.data?.demo_mode ? (
          <button disabled={busy} onClick={retrain}>
            {busy ? "Training…" : "Retrain now"}
          </button>
        ) : null}
      </div>
      <p className="notice">
        All numbers come from simulated data. They show that the method works, not how accurate it
        is with real donors.
      </p>
      <ErrorBanner error={error || metrics.error} />
      {data ? (
        <>
          <ShowupModel model={data.showup} />
          <CampaignModel model={data.campaign} />
          <Buffers buffers={data.learned_buffer} />
        </>
      ) : null}
      {!data && !metrics.error ? <p>Loading…</p> : null}
    </>
  );
}

function ShowupModel({ model }) {
  if (!model) {
    return (
      <section>
        <h2>Which donors come?</h2>
        <p className="empty">No model has been trained. The nearest donors are invited first.</p>
      </section>
    );
  }
  const points = model.history
    .filter((version) => version.test_auc != null)
    .map((version) => ({ label: version.version, value: version.test_auc }));
  return (
    <section>
      <h2>Which donors come?</h2>
      <p>
        {model.current_version
          ? `In use since ${formatDateTime(model.trained_at)}.`
          : "The last model was not better than inviting the nearest donors, so it is not used."}
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Method</th>
              <th className="num">Order quality (AUC)</th>
              <th className="num">Donors among the best 10</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Nearest donors first</td>
              <td className="num">{number(model.baseline_auc, 3)}</td>
              <td className="num">{number(model.top10_baseline, 2)}</td>
            </tr>
            <tr>
              <td>Model</td>
              <td className="num">{number(model.test_auc, 3)}</td>
              <td className="num">{number(model.top10_model, 2)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="hint">
        AUC 0.5 is a random order and 1.0 is a perfect one. Trained on {model.n_train} past
        invitations, tested on {model.n_test} newer ones.
      </p>
      {points.length ? (
        <>
          <h3>AUC of each version</h3>
          <LineChart
            points={points}
            min={0.5}
            max={Math.max(0.8, ...points.map((p) => p.value))}
            reference={model.baseline_auc}
            title="Test AUC of each model version. The dashed line is the baseline."
          />
          <p className="hint">The dashed line is the baseline "nearest donors first".</p>
        </>
      ) : null}
      <VersionTable
        versions={model.history}
        current={model.current_version}
        column="AUC"
        value={(version) => number(version.test_auc, 3)}
      />
    </section>
  );
}

function CampaignModel({ model }) {
  if (!model) {
    return (
      <section>
        <h2>Where do campaigns work?</h2>
        <p className="empty">No campaign model is trained yet, so there are no campaign recommendations.</p>
      </section>
    );
  }
  const current = model.history.find((version) => version.version === model.current_version);
  return (
    <section>
      <h2>Where do campaigns work?</h2>
      <p>
        {current
          ? `The newest model ranks the areas. In its test it ${current.promoted ? "passed" : "did not pass"} the comparison with the simpler methods, which never replace it.`
          : "No campaign model is in use. Train the campaign model again to get recommendations."}
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Method</th>
              <th className="num">Mean error (donations)</th>
              <th className="num">Best area found</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Rules</td>
              <td className="num">–</td>
              <td className="num">{percent(model.rule_top1_hit)}</td>
            </tr>
            <tr>
              <td>Sum of donor scores</td>
              <td className="num">{number(model.m1_mae, 2)}</td>
              <td className="num">{percent(model.m1_top1_hit)}</td>
            </tr>
            <tr>
              <td>Model</td>
              <td className="num">{number(model.mae, 2)}</td>
              <td className="num">{percent(model.model_top1_hit)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <VersionTable
        versions={model.history}
        current={model.current_version}
        column="Mean error"
        value={(version) => number(version.mae, 2)}
        weaker="Replaced by a newer one"
      />
    </section>
  );
}

function VersionTable({ versions, current, column, value, weaker = "Not good enough" }) {
  return (
    <details>
      <summary>All versions ({versions.length})</summary>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Trained</th>
              <th className="num">{column}</th>
              <th>Used?</th>
            </tr>
          </thead>
          <tbody>
            {[...versions].reverse().map((version) => (
              <tr key={version.version}>
                <td>{formatDateTime(version.trained_at)}</td>
                <td className="num">{value(version)}</td>
                <td>
                  {version.version === current ? "In use now" : null}
                  {version.version !== current && !version.promoted ? weaker : null}
                  {version.version !== current && version.promoted ? "Used before" : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Buffers({ buffers }) {
  const rows = Object.entries(buffers).flatMap(([centre, values]) =>
    Object.entries(values).map(([urgency, value]) => ({ centre, urgency, value })),
  );
  return (
    <section>
      <h2>How many donors to confirm per unit</h2>
      {rows.length ? (
        <ul>
          {rows.map(({ centre, urgency, value }) => (
            <li key={`${centre} ${urgency}`}>
              {centre.replaceAll("_", " ")}, {urgency}: {number(value, 2)} donors per unit
            </li>
          ))}
        </ul>
      ) : (
        <p className="empty">
          Not enough outcomes yet. The standard values are used: 1.5 for normal and 2 for urgent
          requests.
        </p>
      )}
    </section>
  );
}
