/**
 * Sample answers for VITE_API_URL=mock, so the screens work without a backend.
 * The JSON files are real answers of the API with simulated donors. Actions
 * change only the copy in memory.
 */
import { getDevUser } from "../auth.js";
import bookings from "./bookings.json";
import campaigns from "./campaigns.json";
import centresAndAreas from "./reference.json";
import metrics from "./metrics.json";
import progress from "./progress.json";
import proposedWave from "./proposed-wave.json";
import requests from "./requests.json";
import unclear from "./unclear-replies.json";

const db = structuredClone({ requests, bookings, campaigns, unclear });

const findRequest = (id) => db.requests.items.find((r) => r.request_id === id);
const setStatus = (id, status) => Object.assign(findRequest(id), { status });

/** Pairs of "METHOD path pattern" and handler. Path parts in brackets go to the handler. */
const routes = [
  ["GET /me", () => ({ user_id: getDevUser().split(":")[0], groups: [getDevUser().split(":")[1]] })],
  ["GET /health", () => ({ status: "ok", now: new Date().toISOString(), demo_mode: true })],
  ["GET /reference/(centres|areas)", (_, kind) => ({ items: centresAndAreas[kind] })],
  ["GET /requests", (_, __, query) => filterRequests(query.get("status"))],
  ["POST /requests", createRequest],
  ["GET /requests/([^/]+)", (_, id) => findRequest(id)],
  ["GET /requests/([^/]+)/progress", (_, id) => ({ ...progressOf(id), request_id: id })],
  ["GET /requests/([^/]+)/proposed-wave", () => proposedWave],
  ["GET /requests/([^/]+)/bookings", () => db.bookings],
  ["POST /requests/([^/]+)/approve", (_, id) => setStatus(id, "Recruiting")],
  ["POST /requests/([^/]+)/cancel", (_, id) => setStatus(id, "Cancelled")],
  ["POST /requests/([^/]+)/close", (_, id) => setStatus(id, "Completed")],
  ["GET /unclear-replies", () => db.unclear],
  ["POST /contacts/([^/]+)/([^/]+)/resolve", resolveReply],
  ["POST /bookings/([^/]+)/outcome", recordOutcome],
  ["GET /campaigns", () => db.campaigns],
  ["POST /campaigns/generate", () => db.campaigns],
  ["POST /campaigns/([^/]+)/(decision|result)", updateCampaign],
  ["GET /model/metrics", () => metrics],
  ["POST /model/retrain", () => ({ started: true })],
];

function filterRequests(status) {
  return { items: db.requests.items.filter((r) => !status || r.status === status) };
}

function progressOf(id) {
  const request = findRequest(id);
  if (request.status === "AwaitingApproval") {
    return { ...progress, ...request, waves: [], decisions: [], pending: 0, declined: 0 };
  }
  return { ...progress, ...request };
}

function createRequest(body) {
  const urgent = body.urgency === "urgent";
  const request = {
    ...db.requests.items[0],
    ...body,
    request_id: `r-mock${db.requests.items.length}`,
    status: urgent ? "AwaitingApproval" : "Recruiting",
    confirm_target: Math.ceil(body.units_needed * (urgent ? 2 : 1.5)),
    confirmed: 0,
    standby: 0,
    units_donated: 0,
    created_at: new Date().toISOString(),
  };
  db.requests.items.unshift(request);
  return request;
}

function resolveReply(body, requestId, donorId) {
  db.unclear.items = db.unclear.items.filter((reply) => reply.donor_id !== donorId);
  return { request_id: requestId, donor_id: donorId, intent: body.intent };
}

function recordOutcome(body, bookingId) {
  const booking = db.bookings.items.find((item) => item.booking_id === bookingId);
  return Object.assign(booking, { status: body.outcome });
}

function updateCampaign(body, recId, kind) {
  const rec = db.campaigns.items.find((item) => item.rec_id === decodeURIComponent(recId));
  if (kind === "result") {
    return Object.assign(rec, { status: "done", actual_donations: body.actual_donations });
  }
  const status = body.decision === "accept" ? "accepted" : "rejected";
  return Object.assign(rec, { status, location: body.location ?? null });
}

export async function mockApi(path, { method, body }) {
  const [pathname, search] = path.split("?");
  for (const [route, handler] of routes) {
    const match = `${method} ${pathname}`.match(new RegExp(`^${route}$`));
    if (match) {
      const parts = match.slice(1);
      const args = route === "GET /requests" ? [undefined, new URLSearchParams(search)] : parts;
      return structuredClone(handler(body, ...args));
    }
  }
  throw new Error(`The sample data has no answer for ${method} ${pathname}`);
}
