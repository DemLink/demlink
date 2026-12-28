# 13. Open questions and design issues

This file lists everything that needs a team decision. **OQ** = open question (information or choice missing). **DI** = design issue (contradiction, gap or questionable point found in the PDF guide, with a proposed resolution).

Each item gives a recommendation. Nothing here is decided until the team writes the decision in the "Decision" column and updates the affected documents.

## 1. Open questions

| ID | Question | Affects | Options | Recommendation | Blocks | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| OQ-01 | Product name spelling: "DemLink" or "Dem-Link"? | All texts, bot name | DemLink / Dem-Link | Pick one; this package uses DemLink | S05 texts | |
| OQ-02 | Keep the hospital staff role, or only blood bank staff? | Auth groups, endpoints, dashboard | Keep (create + view) / drop | Keep it, limited to create and view; it shows the real flow from hospital to blood bank | S06 | |
| OQ-03 | Is the optional Level 2 agent (LLM tool-calling) in scope? | Agent | Yes / later | Later; not specified as a slice | - | |
| OQ-04 | What are the real deadlines (build window, demo date)? | Roadmap | - | Map slices to dates once known | Planning | |
| OQ-05 | Weight rule: "above 45 kg" or "45 kg or more"? Earlier team notes said "above 45 kg"; the guide's buttons say "Under 45 kg / 45 kg or more" | Rules, registration buttons | > 45 / ≥ 45 | Confirm with the blood bank and EFDA criteria; then make the button labels match exactly | S03, S05 | |
| OQ-06 | Only exact blood-type matches, or allow red-cell-compatible donors (for example O- for any type)? | Compatibility, rules, API | Exact only / staff option per request | Exact only by default; optional per request chosen by bank staff, if the blood bank approves | S03 | |
| OQ-07 | What does "mixed recruitment strategy" mean? Not defined in the guide | Waves, evaluation | A: top-ranked + exploration share (specified here, ADR-020) / B: exact + compatible types / C: bot + staff phone calls | A, with shares configurable and switchable off | S07 | |
| OQ-08 | List of areas (sub-cities), their approximate coordinates and adjacency | Distance feature, widening, registration buttons, simulator | - | Use Addis Ababa's sub-cities with approximate centre points on a km grid | S03 | |
| OQ-09 | What is "widen the area one step"? | Agent | Adjacent areas ring by ring / distance radius steps (5, 10, 20 km) | Distance radius steps from the centre: level 0 = 5 km, 1 = 10 km, 2 = 20 km, 3 = whole city | S07, S11 | |
| OQ-10 | Reconfirmation: when is "the evening before", how long is the window, and what happens on no answer? | Agent, booking | - | 18:00 the day before (or 2 h after booking if the deadline is within 12 h); window 3 h; no answer → keep booking and flag for staff | S08, S11 | |
| OQ-11 | Which centres and donation time slots? | Slot buttons, centres config | - | One centre and three slots for the demo | S06, S08 | Decided (provisional): retain `bole_centre` and three configurable demo time slots (`08:00–10:00`, `10:00–12:00`, `13:00–15:00`, Addis Ababa local time). Final centre and slot details to be decided in S06/S08. |
| OQ-12 | Campaign days, time slots and venue names | Location recommendation | - | Morning 09:00 and afternoon 14:00; weekends allowed; venue typed by staff on accept | S12 | |
| OQ-13 | Which AWS Region and Bedrock model? | AWS stages | - | A Region where a small text model is offered in Bedrock (cross-Region inference is not available on the Free plan) | S17, S19 | |
| OQ-14 | Final consent text and Amharic message texts; keyword lists for the fallback | Bot, interpretation | - | English first; a fluent team member writes and reviews Amharic; the mentor reviews the consent text | S05, S09 | |
| OQ-15 | Does Adin / AEBIS already do targeted, staged recruitment? | Problem statement, novelty | - | Ask the mentor or the blood service | Report | |
| OQ-16 | Show-up label: count deferred donors as 0 (guide) or as 1 ("came")? | Model, evaluation | - | Keep the guide's label (donated) for ranking; also report "came" rate | S10 | |
| OQ-17 | May urgent requests ignore the 7-day contact cooldown? | Rules | No / staff override per request | No by default; staff override flag per request if approved | S03 | |
| OQ-18 | Is one donation always counted as one unit? | Targets, completion | - | Yes for the prototype | S08 | |
| OQ-19 | When does a request become Completed? | Request states | All primary outcomes recorded / staff closes manually / deadline + 24 h | All primary outcomes recorded, or staff closes manually | S08 | |
| OQ-20 | Quiet hours for messages (for example 22:00 to 07:00)? | Agent | None / quiet hours except urgent | Quiet hours for normal requests only | S11 | |
| OQ-21 | On registration review "Edit": restart from name (guide) or choose the field to edit? | Registration | - | Keep the guide's behaviour for the MVP | S05 | |
| OQ-22 | Blood type shares in the simulator (guide's rough shares) | Simulator | - | Replace with a cited Ethiopian distribution if one is found | S04 | Decided: use documented shares (`O+ 39%, A+ 28%, B+ 20%, AB+ 5%, O- 3%, A- 2%, B- 2%, AB- 1%`) as synthetic assumptions, not verified Ethiopian statistics. Keep configurable in `simulator/config.yaml`. |
| OQ-23 | A "delete my data" bot command? | Privacy | - | Add for any real pilot; optional for the demo | - | |

## 2. Design issues found in the PDF guide

| ID | Issue | Why it matters | Proposed resolution | Status |
| --- | --- | --- | --- | --- |
| DI-01 | The guide's `db.py` calls boto3 directly, and its development setup used real dev DynamoDB tables from laptops | Conflicts with the local-first decision; core logic would depend on AWS | Replace with the Repositories port and SQLite / DynamoDB adapters (ADR-016, ADR-017). Use deterministic `donor_id = tg-<chat_id>` so donor lookup by chat is a key lookup, not a scan | [PROPOSED] |
| DI-02 | The decision log ("notify_staff writes to the decision log") and Telegram `update_id` de-duplication have no table among the six | Both features would be unimplementable as specified | Add `AgentDecisions` and `ProcessedUpdates` tables (ADR-023) | [PROPOSED] |
| DI-03 | Wave sizing uses `missing = target − confirmed` and ignores donors already messaged who have not answered yet | Every check would send another full-size wave while earlier replies are still coming in, so too many donors are messaged | Subtract the expected yes count of pending contacts (sum of their scores) inside a response window; configurable (`subtract_pending`) | [PROPOSED] |
| DI-04 | Urgent requests need staff to approve "the proposed first-wave donors with their scores", but the guide does not say where the proposal is stored | Dashboard cannot show it | Agent `step=propose` stores `proposed_wave` on the request; endpoint `GET /requests/{id}/proposed-wave` | [PROPOSED] |
| DI-05 | A typed reply has no request ID; the guide does not say which request it belongs to | Wrong contact could be updated | Use the donor's most recent open contact; reply "no open request" if none | [PROPOSED] |
| DI-06 | Behaviour for answers after Booked / Completed / Cancelled is unspecified | Confusing donor experience, wrong counts | Yes after Booked → standby; after Completed / Cancelled → closed message | [PROPOSED] |
| DI-07 | `last_donation_band` is self-reported once and never ages. "under_3_months" today becomes eligible later, but the rule blocks it forever if no date is set | Eligible donors wrongly excluded (or the opposite) | Store `last_donation_band_at`; treat "under_3_months" as ineligible until 90 days after it was reported | [PROPOSED] |
| DI-08 | Recording `donated` does not update the donor | The 90-day rule would never trigger after a DemLink donation | Recording `donated` sets `last_donation_date` and increments `past_donations` | [PROPOSED] |
| DI-09 | Behaviour after the deadline passes without enough donors is unspecified | The agent could keep sending messages after the need ended | Stop waves at the deadline, log, notify staff; staff close or cancel | [PROPOSED] |
| DI-10 | Training a campaign-turnout model needs a history of held campaigns; the guide has only recommendations with `actual_donations` | M2 has no training table | Add a `Campaigns` history table (or reuse recommendations marked done plus simulated rows) | [PROPOSED] |
| DI-11 | Telegram send failures (user blocked the bot) are not handled | Failed contacts counted as pending; repeated failures | `delivery_status` on Contact; `reachable=false` on Donor after a 403 "blocked"; rule excludes unreachable donors (not the same as opting out) | [PROPOSED] |
| DI-12 | Feature `is_morning` is defined only in the simulator ("slot before noon"); real requests have no slot when donors are scored | Feature undefined at scoring time | Define as "request deadline before 12:00 local" | [PROPOSED] |
| DI-13 | "Demand" for forecasting is not defined (requested units vs donated units); "expected supply" for campaigns is not defined | Forecast and campaign targets ambiguous | Demand = requested units per week; expected supply = average weekly donations over 4 weeks | [PROPOSED] |
| DI-14 | The show-up score predicts *donation*, but the wave target counts *confirmations* (which already include a buffer for no-shows). Summing donation probabilities to cover missing confirmations double-counts the buffer | Waves larger than needed (wasted messages, donor fatigue), though bounded by max 40 | Option A: train a second "confirms" label for wave sizing. Option B (recommended for MVP): keep the guide's rule as written and measure messages per donation; revisit after evaluation | [OPEN] |
| DI-15 | The guide runs `uvicorn` locally and uses FastAPI's TestClient, but neither `uvicorn` nor `httpx` is in `requirements.txt` | Local run and API tests fail | Add both to `requirements-dev.txt` (not deployed to Lambda) | [PROPOSED] |
| DI-16 | CORS `AllowOrigins: ["*"]` in the guide's template | Any site could call the API with a stolen token | Allow only the CloudFront URL and localhost once the dashboard is hosted | [PROPOSED] |
| DI-17 | Field names `area` and `centre` hold display names | Renaming an area would break data | Use IDs `area_id`, `centre_id` with names in YAML | [PROPOSED] |
| DI-18 | Callback prefixes `yes:` / `no:` overlap conceptually with reconfirmation `rc_yes:` | Harder routing and parsing | Namespaced prefixes `reg:`, `ans:`, `slot:`, `rc:` (05 §4.1) | [PROPOSED] |
| DI-19 | The API invoked the agent Lambda directly from code (`boto3` in `api/main.py`) | Couples the API to AWS; not testable locally | `AgentTrigger` port: local adapter runs the wake-up in-process or queues it; AWS adapter invokes the Lambda asynchronously | [PROPOSED] |
| DI-20 | Booking for a primary donor is created at role assignment, but slot capacity per time slot is not limited | Many donors could pick the same slot | Add `capacity` per slot in `centres.yaml` (default unlimited for the demo) | [OPEN] |
| DI-21 | "Hospital staff" can create requests, but approval and outcomes are bank-only; urgent requests from hospitals then wait for the bank | Acceptable, but should be explicit | Document as intended behaviour | [PROPOSED] |
| DI-22 | The guide's classifier returns only intent and a free-text note; the team now asks for structured output with validation | Free-text notes cannot be validated | Structured `Interpretation` schema with confidence and time fields (06 §4.6) | [PROPOSED] |

## 3. Proposed improvements needing approval (summary)

| Area | Proposal | Reference |
| --- | --- | --- |
| Architecture | Ports and adapters; SQLite local store; local scheduler; polling runner and fake donor CLI; dev auth | ADR-016 to ADR-019, ADR-021 |
| Data | AgentDecisions, ProcessedUpdates, Campaigns tables; new fields (version, features, delivery_status, reachable, last_donation_band_at, accepted_donor_types, search_radius_level, proposed_wave) | 04 |
| Recruitment | Mixed waves (exploit + explore); pending-aware wave size | ADR-020, DI-03 |
| Location recommendation | R factors and weights; M2 Poisson model; promotion rule | ADR-022 |
| Responses | Typed reply mapping; late answers; structured interpretation | DI-05, DI-06, DI-22 |
| Safety | Logging rules; display names; constant-time secret check; rate limit on LLM calls | 08 |
