import assert from "node:assert/strict";
import { test } from "node:test";

import {
  checkRequest,
  defaultDeadline,
  formatDate,
  formatDateTime,
  fromInputValue,
  percent,
  statusName,
  toInputValue,
} from "../src/format.js";

const NOW = "2026-12-22T22:30:00+00:00"; // already 01:30 on the 23rd in Addis Ababa

test("times are shown in Addis Ababa time", () => {
  assert.match(formatDateTime(NOW), /23 Dec.*01:30/);
  assert.match(formatDate("2027-01-02"), /Sat.*2 Jan 2027/);
  assert.equal(formatDateTime(null), "–");
});

test("form values keep Addis Ababa time in both directions", () => {
  assert.equal(toInputValue(NOW), "2026-12-23T01:30");
  assert.equal(new Date(fromInputValue(toInputValue(NOW))).getTime(), new Date(NOW).getTime());
  assert.equal(defaultDeadline(NOW), "2026-12-24T16:00");
});

test("a request is checked before it is sent", () => {
  const good = { bloodType: "O-", units: 4, deadline: "2026-12-23T16:00", centreId: "bole_centre" };
  assert.equal(checkRequest(good, NOW), null);
  assert.equal(checkRequest({ ...good, deadline: "2026-12-23T02:30" }, NOW), null);
  for (const [change, words] of [
    [{ bloodType: "" }, /blood type/],
    [{ units: 0 }, /1 to 20/],
    [{ units: 21 }, /1 to 20/],
    [{ units: 1.5 }, /whole number/],
    [{ centreId: "" }, /centre/],
    [{ deadline: "" }, /deadline/],
    [{ deadline: "2026-12-23T02:29" }, /at least 1 hour/],
  ]) {
    assert.match(checkRequest({ ...good, ...change }, NOW), words);
  }
});

test("labels", () => {
  assert.equal(statusName("AwaitingApproval"), "Waiting for approval");
  assert.equal(statusName("Recruiting"), "Recruiting");
  assert.equal(percent(0.256), "26%");
  assert.equal(percent(null), "–");
});
