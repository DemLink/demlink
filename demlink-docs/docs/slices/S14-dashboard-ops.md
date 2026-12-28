# S14. Dashboard operations and recommendations

**Read first**: [05-api-spec](../05-api-spec.md) §3 (proposed-wave, approve, unclear, bookings, outcome, campaigns, model), [07-agent](../07-agent.md) §9, ADR-022.

## 1. Objective and expected outcome

Add the operational screens: approve the proposed first wave, resolve unclear replies, record outcomes, view and decide campaign recommendations (with results), and the model page. When done, staff can run a whole request and review recommendations without touching the database.

## 2. Scope

- Pages: `ApproveWave` (from RequestDetail when status AwaitingApproval), `UnclearReplies`, `RecordOutcomes` (per request), `Campaigns`, `Model`.
- Model page: current versions, metrics (AUC vs baseline, top-10 vs baseline, campaign MAE and top-1 hit rate), version history table, a simple SVG line chart of test AUC by version (no chart library), and "Retrain now" button when the API allows it (demo mode).
- Navigation entries visible to bank_staff only for these pages.

## 3. Explicit exclusions

New endpoints (all exist from S08, S09, S11, S12, S15); hosting.

## 4. Dependencies and prerequisites

S11, S12, S13 (S15 for model metrics and retrain; show "not available" if the endpoint returns 404 before S15).

## 5. Components and modules

Dashboard pages and components.

## 6. Files and folders

```
dashboard/src/pages/{ApproveWave,UnclearReplies,RecordOutcomes,Campaigns,Model}.jsx
dashboard/src/components/{ScoreTable,FactorBreakdown,LineChart,ConfirmDialog}.jsx
docs/manual-tests/dashboard-ops.md
```

## 7. Implementation steps

1. ApproveWave: table of proposed donors (display name, area, score as %, kind, top reasons), expected total, Approve and Cancel buttons; after approve navigate to detail.
2. UnclearReplies: list with reply text and interpretation; buttons "Count as Yes" / "Count as No"; remove the row on success.
3. RecordOutcomes: bookings of a request with status and buttons Donated / Deferred / No-show (confirm dialog); show request Completed message when done.
4. Campaigns: list grouped by week and blood type: area, date, time, expected donors, method badge (new ones always "Ranked by model"), reason, expandable rule score for comparison; the notice "No campaign model is trained yet" when there is none; Accept (with optional location input) / Reject; for accepted, "Record result" with a number input; "Generate now" button.
5. Model: as in scope; label all metrics "simulated data".
6. Disable buttons while a call is in flight; show API errors.

## 8. Interfaces, contracts and data structures

05 §3 endpoints listed in Read first.

## 9. Acceptance criteria

1. An urgent request can be approved from the UI and moves to Recruiting.
2. An unclear reply resolved as Yes disappears and the donor receives slot buttons (visible in the fake donor CLI).
3. Recording all outcomes marks the request Completed in the UI.
4. Campaign accept, reject and result recording work; method badge and rule score for comparison are shown; without a model the notice is shown.
5. The model page shows metrics and the AUC chart; Retrain now (demo mode) updates the version after completion.
6. hospital_staff do not see these pages.
7. `npm run build` passes.

## 10. Test scenarios

Manual checklist `docs/manual-tests/dashboard-ops.md` covering each criterion, including error paths (approve twice → error banner; outcome on a cancelled booking → error banner).

## 11. Commands

```bash
cd dashboard && npm run dev
npm run build
```

## 12. Expected test results

Build passes; checklist completed.

## 13. Error handling and edge cases

Proposal empty (no candidates) → message "no eligible donors found; consider widening or cancelling"; recommendations empty → explanation text; model endpoints missing → "not available yet".

## 14. Security and safety

Only display names; no phone numbers. Confirmation dialogs for outcomes and approvals. Simulated-data label on model page.

## 15. Documentation updates

Manual checklist results.

## 16. Definition of Done

- [ ] Five pages working against the local API
- [ ] Build passes; checklist completed
- [ ] Common Definition of Done met
