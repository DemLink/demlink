import { statusName } from "../format.js";

const TONES = {
  AwaitingApproval: "attention",
  Escalated: "attention",
  proposed: "attention",
  Booked: "good",
  Completed: "good",
  donated: "good",
  accepted: "good",
  done: "good",
};

export default function StatusBadge({ status }) {
  return <span className={`badge ${TONES[status] || ""}`}>{statusName(status)}</span>;
}
