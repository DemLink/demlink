import { formatDateTime } from "../format.js";

const ACTIONS = {
  propose: "Proposed donors",
  send_wave: "Sent invitations",
  wait: "Waited",
  escalate: "Asked for help",
  widen_area: "Widened the area",
  book: "Fully booked",
  promote_standby: "Used standby",
  reopen: "Reopened",
  reconfirm: "Asked again",
  notify_staff: "Needs staff",
  error: "Problem",
};

/** What the agent did and why, newest first. */
export default function DecisionLog({ decisions }) {
  if (!decisions.length) return <p>The agent has not decided anything yet.</p>;
  return (
    <ol className="log">
      {decisions.toReversed().map((decision, index) => (
        <li key={decisions.length - index} className={decision.action === "notify_staff" ? "attention" : ""}>
          <time dateTime={decision.decided_at}>{formatDateTime(decision.decided_at)}</time>
          <strong>{ACTIONS[decision.action] || decision.action}</strong>
          <span>{decision.explanation}</span>
        </li>
      ))}
    </ol>
  );
}
