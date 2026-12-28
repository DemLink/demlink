import { useState } from "react";
import { Link } from "react-router-dom";

import ErrorBanner from "../components/ErrorBanner.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { formatDateTime, statusName } from "../format.js";
import { useApi } from "../hooks.js";

const STATUSES = ["AwaitingApproval", "Recruiting", "Escalated", "Booked", "Completed", "Cancelled"];

export default function RequestsList() {
  const [status, setStatus] = useState("");
  const path = status ? `/requests?status=${status}` : "/requests";
  const { data, error } = useApi(path, { every: 10_000 });

  return (
    <>
      <div className="title-row">
        <h1>Blood requests</h1>
        <Link className="button primary" to="/requests/new">
          New request
        </Link>
      </div>
      <label>
        Status{" "}
        <select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All</option>
          {STATUSES.map((name) => (
            <option key={name} value={name}>
              {statusName(name)}
            </option>
          ))}
        </select>
      </label>
      <ErrorBanner error={error} />
      {data ? <RequestTable requests={data.items} /> : null}
      {!data && !error ? <p>Loading…</p> : null}
    </>
  );
}

function RequestTable({ requests }) {
  if (!requests.length) {
    return <p className="empty">There are no requests here. Create one with "New request".</p>;
  }
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Blood type</th>
            <th className="num">Units</th>
            <th className="num">Confirmed</th>
            <th>Status</th>
            <th>Urgency</th>
            <th>Deadline</th>
            <th>
              <span className="visually-hidden">Open</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {requests.map((request) => (
            <tr key={request.request_id}>
              <td>
                <strong className="blood-type">{request.blood_type}</strong>
              </td>
              <td className="num">{request.units_needed}</td>
              <td className="num">
                {request.confirmed} of {request.confirm_target}
              </td>
              <td>
                <StatusBadge status={request.status} />
              </td>
              <td>{statusName(request.urgency)}</td>
              <td>{formatDateTime(request.deadline)}</td>
              <td>
                <Link to={`/requests/${request.request_id}`}>
                  Open<span className="visually-hidden"> {request.request_id}</span>
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
