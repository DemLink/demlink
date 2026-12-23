# S13. Dashboard core

**Read first**: [05-api-spec](../05-api-spec.md) §1 to §3, [01-overview](../01-overview-and-requirements.md) FR-REQ, FR-AUTH, [10-local-development](../10-local-development.md) §4 and §6, ADR-006, ADR-007, ADR-021.

## 1. Objective and expected outcome

Create the React (Vite) dashboard with a switchable authentication layer (dev mode locally, Cognito later), an API helper, routing, and the core screens: requests list, new request form and request detail with live progress. When done, staff can create and follow requests in the browser against the local API.

## 2. Scope

- Vite React app in `dashboard/`.
- `src/auth.js`: `getAuthHeaders()`, `getCurrentUser()`, `signOut()`; dev mode reads `VITE_DEV_USER` and sends `X-Dev-User`; Cognito mode uses Amplify (`fetchAuthSession` ID token) but is only wired, not tested, until S18.
- `src/api.js`: `api(path, options)` adding auth headers, parsing errors `{detail, code}`.
- Pages: `RequestsList`, `NewRequest`, `RequestDetail` (progress bar confirmed/target, standby, pending, waves table, decision log, cancel button for bank_staff), `NotFound`.
- Polling every 10 s on the detail page with cleanup.
- Simple layout (header with user and role, nav). Plain CSS file; no CSS framework.
- Mock mode (`VITE_API_URL=mock`) serving JSON fixtures, so work can start before S06 endpoints exist.

## 3. Explicit exclusions

Approve wave, unclear replies, outcomes, campaigns, model page (S14). Hosting (S20). Cognito pool creation (S18).

## 4. Dependencies and prerequisites

S06 endpoints (or mock mode). Node 20.

## 5. Components and modules

Dashboard app, auth module, API helper, pages.

## 6. Files and folders

```
dashboard/package.json  dashboard/vite.config.js  dashboard/index.html  dashboard/.env.example
dashboard/src/{main.jsx,App.jsx,auth.js,api.js,styles.css}
dashboard/src/pages/{RequestsList,NewRequest,RequestDetail,NotFound}.jsx
dashboard/src/components/{ProgressBar,DecisionLog,WavesTable,ErrorBanner}.jsx
dashboard/src/mocks/*.json
docs/manual-tests/dashboard-core.md
```

## 7. Implementation steps

1. `npm create vite@latest dashboard -- --template react`; add `react-router-dom`, `aws-amplify`, `@aws-amplify/ui-react` (approved).
2. Auth module with the two modes; in Cognito mode, wrap the app in Amplify's `Authenticator` with `hideSignUp`.
3. API helper: base URL from `VITE_API_URL`; JSON; throw `Error` with `detail` and `code`; 401 → show "please sign in again".
4. RequestsList: table (blood type, units, target, confirmed, status, deadline in Africa/Addis_Ababa), status filter, link to detail, "New request" button.
5. NewRequest: form with validation mirroring the API (blood type select of 8, units 1 to 20, deadline datetime-local converted to ISO with +03:00, centre select from `/reference/centres`, urgency radio); show API errors.
6. RequestDetail: fetch `/requests/{id}` and `/requests/{id}/progress`; poll every 10 s; components for progress, waves (number, time, size, exploit, explore, expected) and decision log (time, action, explanation); cancel with confirm dialog for bank_staff; hide actions for hospital_staff.
7. Role awareness from `/me`.
8. Manual test checklist file.

## 8. Interfaces, contracts and data structures

Uses 05 §3: `POST/GET /requests`, `GET /requests/{id}`, `GET /requests/{id}/progress`, `POST /requests/{id}/cancel`, `GET /me`, `GET /reference/centres`.

## 9. Acceptance criteria

1. With the local API and `VITE_AUTH_MODE=dev`, a bank user can create an urgent request and see it in the list with target 8 for 4 units.
2. The detail page updates within 10 s after the agent sends a wave (check with `simulate-request` or `fake-donor`).
3. Hospital users do not see the cancel button; if they call it anyway the API returns 403 and the banner shows it.
4. API errors display the `detail` text.
5. Leaving the detail page stops polling (no console errors).
6. `npm run build` succeeds with no errors.

## 10. Test scenarios

Manual checklist (`docs/manual-tests/dashboard-core.md`): create valid request; invalid deadline shows error; list filter; detail polling; cancel flow; hospital role view; API down shows error banner. Automated frontend tests are not in the approved stack (adding Vitest needs approval).

## 11. Commands

```bash
cd dashboard && npm install && cp .env.example .env.local && npm run dev
npm run build
```

## 12. Expected test results

Build succeeds; every manual checklist item ticked in the report with a screenshot or short note.

## 13. Error handling and edge cases

Network error → banner and retry on next poll; 401 → sign-in message; empty list → friendly empty state; times always shown in Africa/Addis_Ababa.

## 14. Security and safety

No secrets in the dashboard; dev mode only with local API; no personal donor data displayed beyond display names (none on these screens).

## 15. Documentation updates

Add screenshots or notes to `docs/manual-tests/dashboard-core.md`.

## 16. Definition of Done

- [ ] Three core pages working against the local API
- [ ] Auth module with dev mode; Cognito mode wired
- [ ] Build passes; manual checklist completed
- [ ] Common Definition of Done met
