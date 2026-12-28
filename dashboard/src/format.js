/** Text and time helpers. All times are shown in Addis Ababa time (UTC+3 all year). */

export const TIME_ZONE = "Africa/Addis_Ababa";
const OFFSET = "+03:00";
const HOUR = 3_600_000;

export const BLOOD_TYPES = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"];

const formatters = {
  dateTime: { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" },
  date: { weekday: "short", day: "numeric", month: "short", year: "numeric" },
  time: { hour: "2-digit", minute: "2-digit" },
};
for (const [name, options] of Object.entries(formatters)) {
  formatters[name] = new Intl.DateTimeFormat("en-GB", {
    ...options,
    hourCycle: "h23",
    timeZone: TIME_ZONE,
  });
}

export const formatDateTime = (iso) => (iso ? formatters.dateTime.format(new Date(iso)) : "–");
export const formatTime = (iso) => formatters.time.format(new Date(iso));
/** Format a calendar date such as 2027-01-02. */
export const formatDate = (day) => formatters.date.format(new Date(`${day}T12:00:00${OFFSET}`));

/** Value for a datetime-local input that shows Addis Ababa time. */
export function toInputValue(moment) {
  return new Date(new Date(moment).getTime() + 3 * HOUR).toISOString().slice(0, 16);
}

/** ISO text with offset from a datetime-local input. */
export const fromInputValue = (value) => `${value}:00${OFFSET}`;

/** Tomorrow at 16:00 Addis Ababa time. */
export function defaultDeadline(now) {
  const tomorrow = new Date(new Date(now).getTime() + 24 * HOUR);
  return `${toInputValue(tomorrow).slice(0, 10)}T16:00`;
}

export const percent = (share) => (share == null ? "–" : `${Math.round(share * 100)}%`);
export const number = (value, digits = 1) => (value == null ? "–" : value.toFixed(digits));

const STATUS_NAMES = {
  AwaitingApproval: "Waiting for approval",
  Booked: "Fully booked",
  no_show: "Did not come",
  deferred: "Deferred by staff",
  reconfirmed: "Confirmed again",
};

/** Readable form of any status, for example "Waiting for approval". */
export function statusName(status) {
  return STATUS_NAMES[status] || status[0].toUpperCase() + status.slice(1);
}

/** Same checks as the API, so mistakes show before sending. Returns a text or null. */
export function checkRequest({ bloodType, units, deadline, centreId }, now) {
  if (!BLOOD_TYPES.includes(bloodType)) return "Choose a blood type.";
  if (!Number.isInteger(units) || units < 1 || units > 20) {
    return "Units must be a whole number from 1 to 20.";
  }
  if (!centreId) return "Choose a donation centre.";
  if (!deadline) return "Enter a deadline.";
  if (new Date(fromInputValue(deadline)) - new Date(now) < HOUR) {
    return "The deadline must be at least 1 hour from now.";
  }
  return null;
}
