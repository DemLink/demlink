import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { post } from "../api.js";
import ConfirmDialog from "../components/ConfirmDialog.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import ScoreTable from "../components/ScoreTable.jsx";
import { number } from "../format.js";
import { useAction, useApi, useAreaNames } from "../hooks.js";

export default function ApproveWave() {
  const { id } = useParams();
  const navigate = useNavigate();
  const request = useApi(`/requests/${id}`, { every: 5_000 });
  const wave = useApi(`/requests/${id}/proposed-wave`, { every: 5_000 });
  const areaNames = useAreaNames();
  const { busy, error, run } = useAction();
  const [question, setQuestion] = useState(null); // "approve" or "cancel"
  const back = <Link to={`/requests/${id}`}>Back to the request</Link>;

  async function act() {
    const done = await run(() => post(`/requests/${id}/${question}`));
    setQuestion(null);
    if (done) navigate(`/requests/${id}`);
  }

  if (!request.data || !wave.data) {
    const problem = request.error || wave.error;
    return problem ? <ErrorBanner error={problem} /> : <p>Loading…</p>;
  }
  const { status, blood_type: bloodType } = request.data;
  const { donors, expected_total: expected } = wave.data;
  const isWaiting = status === "AwaitingApproval";

  return (
    <>
      <h1>First {bloodType} donors to invite</h1>
      {!isWaiting ? <p>Nothing waits for approval here.</p> : null}
      {isWaiting && donors.length ? (
        <>
          <p>
            The agent proposes {donors.length} donors and expects about {number(expected, 0)} of
            them to come. No message is sent until you approve.
          </p>
          <ScoreTable donors={donors} areaNames={areaNames} />
        </>
      ) : null}
      {isWaiting && !donors.length ? (
        <p className="empty">
          No proposal yet. The agent is still searching, or it found no eligible donors. If this
          does not change, approve to search a wider area again, or cancel the request.
        </p>
      ) : null}
      <ErrorBanner error={error || request.error || wave.error} />
      <div className="actions">
        {isWaiting ? (
          <>
            <button className="primary" onClick={() => setQuestion("approve")}>
              Approve
            </button>
            <button className="quiet" onClick={() => setQuestion("cancel")}>
              Cancel request
            </button>
          </>
        ) : null}
        {back}
      </div>
      {question ? (
        <ConfirmDialog
          title={question === "approve" ? "Invite these donors?" : "Cancel this request?"}
          confirmText={question === "approve" ? "Approve and invite" : "Cancel request"}
          busy={busy}
          onConfirm={act}
          onClose={() => setQuestion(null)}
        >
          <p>
            {question === "approve"
              ? "The messages go out right away. The agent then invites more donors by itself when needed."
              : "No donor will be invited."}
          </p>
        </ConfirmDialog>
      ) : null}
    </>
  );
}
