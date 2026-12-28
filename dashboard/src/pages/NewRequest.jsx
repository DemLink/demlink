import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { post } from "../api.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import {
  BLOOD_TYPES,
  checkRequest,
  defaultDeadline,
  fromInputValue,
  toInputValue,
} from "../format.js";
import { useAction, useApi } from "../hooks.js";
import { useUser } from "../user.js";

export default function NewRequest() {
  const centres = useApi("/reference/centres");
  // The API may run on an accelerated clock, so its time is used, not the computer's.
  const health = useApi("/health");

  return (
    <>
      <h1>New blood request</h1>
      <ErrorBanner error={centres.error || health.error} />
      {centres.data && health.data ? (
        <RequestForm centres={centres.data.items} now={health.data.now} />
      ) : null}
    </>
  );
}

function RequestForm({ centres, now }) {
  const user = useUser();
  const navigate = useNavigate();
  const { busy, error, run } = useAction();
  const [problem, setProblem] = useState(null);
  const [form, setForm] = useState({
    bloodType: "",
    units: "1",
    centreId: centres.length === 1 ? centres[0].id : "",
    deadline: defaultDeadline(now),
    urgency: "urgent",
    cooldownOverride: false,
  });
  const change = (event) => {
    const { name, value, checked, type } = event.target;
    setForm((old) => ({ ...old, [name]: type === "checkbox" ? checked : value }));
  };

  async function submit(event) {
    event.preventDefault();
    const values = { ...form, units: Number(form.units) };
    const found = checkRequest(values, now);
    setProblem(found ? { message: found } : null);
    if (found) return;
    const created = await run(() =>
      post("/requests", {
        blood_type: values.bloodType,
        units_needed: values.units,
        centre_id: values.centreId,
        deadline: fromInputValue(values.deadline),
        urgency: values.urgency,
        ...(values.cooldownOverride ? { cooldown_override: true } : {}),
      }),
    );
    if (created) navigate(`/requests/${created.request_id}`);
  }

  return (
    <form className="form" onSubmit={submit} noValidate>
      <label>
        Blood type
        <select name="bloodType" value={form.bloodType} onChange={change}>
          <option value="">Choose…</option>
          {BLOOD_TYPES.map((type) => (
            <option key={type}>{type}</option>
          ))}
        </select>
      </label>
      <label>
        Units needed
        <input name="units" type="number" min="1" max="20" value={form.units} onChange={change} />
      </label>
      <label>
        Donation centre
        <select name="centreId" value={form.centreId} onChange={change}>
          <option value="">Choose…</option>
          {centres.map((centre) => (
            <option key={centre.id} value={centre.id}>
              {centre.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Deadline (Addis Ababa time)
        <input
          name="deadline"
          type="datetime-local"
          min={toInputValue(now)}
          value={form.deadline}
          onChange={change}
        />
      </label>
      <fieldset>
        <legend>Urgency</legend>
        <label className="choice">
          <input
            type="radio"
            name="urgency"
            value="urgent"
            checked={form.urgency === "urgent"}
            onChange={change}
          />
          <span>
            Urgent
            <small>Blood bank staff approve the first group of donors.</small>
          </span>
        </label>
        <label className="choice">
          <input
            type="radio"
            name="urgency"
            value="normal"
            checked={form.urgency === "normal"}
            onChange={change}
          />
          <span>
            Normal
            <small>Invitations go out right away.</small>
          </span>
        </label>
      </fieldset>
      {user.isBank ? (
        <label className="choice">
          <input
            type="checkbox"
            name="cooldownOverride"
            checked={form.cooldownOverride}
            onChange={change}
          />
          <span>
            Also invite donors who were contacted in the last 7 days
            <small>Only for real emergencies. All other donor rules still apply.</small>
          </span>
        </label>
      ) : null}
      <ErrorBanner error={problem || error} />
      <button className="primary" disabled={busy}>
        Create request
      </button>
    </form>
  );
}
