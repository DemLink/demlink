import { Link } from "react-router-dom";

import { post } from "../api.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import { formatDateTime } from "../format.js";
import { useAction, useApi } from "../hooks.js";

const SOURCES = {
  llm: "Language model",
  keywords: "Known words",
  fallback_unclear: "No known words",
};

export default function UnclearReplies() {
  const { data, error, reload } = useApi("/unclear-replies", { every: 10_000 });
  const action = useAction();

  async function resolve(reply, intent) {
    await action.run(() =>
      post(`/contacts/${reply.request_id}/${reply.donor_id}/resolve`, { intent }),
    );
    reload();
  }

  return (
    <>
      <h1>Unclear replies</h1>
      <p>Donors wrote these messages, and the system does not know if they mean yes or no.</p>
      <ErrorBanner error={action.error || error} />
      {!data && !error ? <p>Loading…</p> : null}
      {data && !data.items.length ? <p className="empty">There is nothing to check.</p> : null}
      <ul className="cards">
        {(data?.items || []).map((reply) => (
          <li key={`${reply.request_id}/${reply.donor_id}`} className="card">
            <blockquote>{reply.reply_text}</blockquote>
            <p>
              {reply.display_name}, {formatDateTime(reply.answered_at)}, for{" "}
              <Link to={`/requests/${reply.request_id}`}>this request</Link>.{" "}
              {reply.interpretation ? (
                <span className="hint">
                  Checked by: {SOURCES[reply.interpretation.source] || "unknown"}
                  {reply.interpretation.preferred_time
                    ? `. Time mentioned: ${reply.interpretation.preferred_time}`
                    : ""}
                </span>
              ) : null}
            </p>
            <div className="actions">
              <button disabled={action.busy} onClick={() => resolve(reply, "yes")}>
                Count as Yes
              </button>
              <button disabled={action.busy} onClick={() => resolve(reply, "no")}>
                Count as No
              </button>
            </div>
          </li>
        ))}
      </ul>
      <p className="hint">After "Yes" the donor still chooses a time before anything is booked.</p>
    </>
  );
}
