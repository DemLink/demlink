import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { post } from "../api.js";
import ConfirmDialog from "../components/ConfirmDialog.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { formatDateTime } from "../format.js";
import { useAction, useApi } from "../hooks.js";

const OUTCOMES = {
  donated: {
    button: "Donated",
    text: "The donor is not invited again until the waiting period is over.",
  },
  deferred: {
    button: "Deferred",
    text: "The donor came, but the medical staff did not accept a donation today.",
  },
  no_show: { button: "Did not come", text: "The donor did not come to the centre." },
};
const OPEN = ["booked", "reconfirmed"];

export default function RecordOutcomes() {
  const { id } = useParams();
  const request = useApi(`/requests/${id}`);
  const bookings = useApi(`/requests/${id}/bookings`);
  const { busy, error, run } = useAction();
  const [question, setQuestion] = useState(null); // { booking, outcome }

  async function record() {
    const { booking, outcome } = question;
    await run(() => post(`/bookings/${booking.booking_id}/outcome`, { outcome }));
    setQuestion(null);
    request.reload();
    bookings.reload();
  }

  async function close() {
    await run(() => post(`/requests/${id}/close`));
    request.reload();
  }

  const items = bookings.data?.items;
  const status = request.data?.status;
  const nothingOpen = items && !items.some((b) => OPEN.includes(b.status));
  return (
    <>
      <h1>Bookings and outcomes</h1>
      {status === "Completed" ? (
        <p className="success" role="status">
          This request is completed. {request.data.units_donated} of {request.data.units_needed}{" "}
          units were donated.
        </p>
      ) : null}
      <ErrorBanner error={error || bookings.error || request.error} />
      {items && !items.length ? <p className="empty">Nobody is booked yet.</p> : null}
      {items?.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Donor</th>
                <th>Time</th>
                <th>Status</th>
                <th>What happened?</th>
              </tr>
            </thead>
            <tbody>
              {items.map((booking) => (
                <tr key={booking.booking_id}>
                  <td>{booking.display_name}</td>
                  <td>{formatDateTime(booking.slot_time)}</td>
                  <td>
                    <StatusBadge status={booking.status} />
                  </td>
                  <td>
                    {OPEN.includes(booking.status) ? (
                      <div className="actions tight">
                        {Object.entries(OUTCOMES).map(([outcome, { button }]) => (
                          <button
                            key={outcome}
                            disabled={busy}
                            onClick={() => setQuestion({ booking, outcome })}
                          >
                            {button}
                          </button>
                        ))}
                      </div>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <div className="actions">
        {nothingOpen && ["Recruiting", "Escalated", "Booked"].includes(status) ? (
          <button disabled={busy} onClick={close}>
            Close request
          </button>
        ) : null}
        <Link to={`/requests/${id}`}>Back to the request</Link>
      </div>
      {question ? (
        <ConfirmDialog
          title={`${question.booking.display_name}: ${OUTCOMES[question.outcome].button}?`}
          confirmText="Save"
          busy={busy}
          onConfirm={record}
          onClose={() => setQuestion(null)}
        >
          <p>{OUTCOMES[question.outcome].text} This cannot be changed later.</p>
        </ConfirmDialog>
      ) : null}
    </>
  );
}
