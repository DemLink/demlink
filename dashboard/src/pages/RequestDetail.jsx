import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { post } from "../api.js";
import ConfirmDialog from "../components/ConfirmDialog.jsx";
import DecisionLog from "../components/DecisionLog.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import ProgressBar from "../components/ProgressBar.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import WavesTable from "../components/WavesTable.jsx";
import { formatDateTime, statusName } from "../format.js";
import { useAction, useApi } from "../hooks.js";
import { useUser } from "../user.js";

const FINISHED = ["Completed", "Cancelled"];

export default function RequestDetail() {
  const { id } = useParams();
  const details = useApi(`/requests/${id}`, { every: 10_000 });
  const progress = useApi(`/requests/${id}/progress`, { every: 10_000 });
  const request = details.data;
  const error = details.error || progress.error;

  if (!request) return error ? <ErrorBanner error={error} /> : <p>Loading…</p>;
  return (
    <>
      <div className="title-row">
        <h1>
          {request.units_needed} {request.units_needed === 1 ? "unit" : "units"} of{" "}
          {request.blood_type}
        </h1>
        <StatusBadge status={request.status} />
      </div>
      <p>
        {statusName(request.urgency)} request, needed by {formatDateTime(request.deadline)}.
        Created by {request.requester} on {formatDateTime(request.created_at)}.
        {request.cancel_reason ? ` Reason for cancelling: ${request.cancel_reason}` : ""}
      </p>
      <ErrorBanner error={error} />
      <Actions
        request={request}
        onChange={() => {
          details.reload();
          progress.reload();
        }}
      />
      {progress.data ? <ProgressSections progress={progress.data} /> : null}
    </>
  );
}

function ProgressSections({ progress }) {
  return (
    <>
      <section>
        <h2>Donors</h2>
        <dl className="facts">
          <Fact
            name="Confirmed"
            value={`${progress.confirmed} of ${progress.confirm_target}`}
          />
          <Fact name="Standby" value={progress.standby} />
          <Fact name="No answer yet" value={progress.pending} />
          <Fact name="Said no or later" value={progress.declined} />
          <Fact
            name="Donated"
            value={`${progress.units_donated} of ${progress.units_needed} units`}
          />
        </dl>
        <ProgressBar
          confirmed={progress.confirmed}
          target={progress.confirm_target}
          needed={progress.units_needed}
        />
      </section>
      <section>
        <h2>What the agent did</h2>
        <DecisionLog decisions={progress.decisions} />
      </section>
      <section>
        <h2>Invitations</h2>
        <WavesTable waves={progress.waves} />
      </section>
    </>
  );
}

function Fact({ name, value }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function Actions({ request, onChange }) {
  const user = useUser();
  const { busy, error, run } = useAction();
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  const waiting = request.status === "AwaitingApproval";
  const path = `/requests/${request.request_id}`;
  if (!user.isBank) return null;

  async function cancel() {
    const done = await run(() => post(`${path}/cancel`, { reason: reason.trim() || null }));
    setAsking(false);
    if (done) onChange();
  }

  return (
    <>
      <div className="actions">
        {waiting ? (
          <Link className="button primary" to={`${path}/approve`}>
            Review the first donors
          </Link>
        ) : (
          <Link className="button" to={`${path}/outcomes`}>
            Bookings and outcomes
          </Link>
        )}
        {FINISHED.includes(request.status) ? null : (
          <button className="quiet" onClick={() => setAsking(true)}>
            Cancel request
          </button>
        )}
      </div>
      <ErrorBanner error={error} />
      {asking ? (
        <ConfirmDialog
          title="Cancel this request?"
          confirmText="Cancel request"
          busy={busy}
          onConfirm={cancel}
          onClose={() => setAsking(false)}
        >
          <p>Donors who already said yes get a message that they are not needed.</p>
          <label>
            Reason (optional)
            <input
              value={reason}
              maxLength={300}
              onChange={(event) => setReason(event.target.value)}
            />
          </label>
        </ConfirmDialog>
      ) : null}
    </>
  );
}
