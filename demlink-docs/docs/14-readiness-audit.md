# 14. Implementation-readiness audit

This review was done after writing the package, reading each slice as a coding agent about to implement it. For each slice it asks: Do I know exactly what to build? Are dependencies clear? Are inputs and outputs defined? Are the database structures and API contracts documented? Are the acceptance criteria testable? Are the tests enough? Can I build it without guessing architecture? Are there unresolved questions first?

Legend: ✅ yes · ⚠️ yes, with a noted gap or default · ⛔ blocked until a decision.

## 1. Per-slice results

| Slice | Build clear | Deps clear | I/O defined | DB/API documented | Criteria testable | Tests enough | No arch guessing | Must decide first |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S01 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | Approve ADR-016; version pinning policy (minor) |
| S02 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | Approve ADR-017, ADR-019, ADR-023 |
| S03 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ⛔ OQ-05 wording, ⚠️ OQ-08 area values (placeholders work for code and tests), OQ-09 radius steps (default given), OQ-17 |
| S04 | ✅ | ✅ | ✅ | ✅ | ✅ | ⚠️ statistical tests need fixed seeds and tolerances (given) | ✅ | OQ-22 (guide shares used meanwhile) |
| S05 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ⚠️ OQ-14 Amharic and consent texts (English placeholders allowed); OQ-21 (default given) |
| S06 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | OQ-02 hospital role (default: keep); OQ-11 centres (placeholders) |
| S07 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ⚠️ DI-14 left as the guide's rule | ⛔ OQ-07 / ADR-020 (code path ships with share 0 if not approved); DI-03 approval |
| S08 | ✅ | ✅ | ✅ | ✅ (adds `reconfirm_sent_at`) | ✅ | ✅ | ✅ | OQ-19 (default given), OQ-10 (S11), ⚠️ DI-20 slot capacity open |
| S09 | ✅ | ✅ | ✅ | ✅ | ✅ | ⚠️ Amharic test lines and keywords missing until OQ-14 | ✅ | OQ-14 |
| S10 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | OQ-16 (default given) |
| S11 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ (time compression rule now fixed) | OQ-10 (defaults given), ⚠️ OQ-20 quiet hours (hook only) |
| S12 | ✅ | ✅ | ✅ | ✅ | ✅ (hand example provided) | ✅ | ⚠️ M1 campaign context (distance 0) is a stated assumption | ⛔ ADR-022 approval (weights, factors, M2); OQ-12 (defaults given) |
| S13 | ✅ | ✅ | ✅ | ✅ | ⚠️ manual checks only | ⚠️ no automated UI tests (Vitest not approved) | ✅ | - |
| S14 | ✅ | ✅ | ✅ | ✅ | ⚠️ manual checks only | ⚠️ same | ✅ | - |
| S15 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | - |
| S16 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | - |
| S17 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ⛔ OQ-13 Region and model; ⚠️ capacity numbers depend on the free allowance at deployment time |
| S18 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ⚠️ interim NoopAgentTrigger until S19 | OQ-02 |
| S19 | ✅ | ✅ | ✅ | ✅ | ✅ (live test manual) | ✅ | ✅ | OQ-13 |
| S20 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | - |

## 2. Gaps found and how they were handled

| # | Gap | Where | Handling |
| --- | --- | --- | --- |
| G1 | The guide never defined "mixed recruitment" | S07 | Defined as exploit + explore (ADR-020, Proposed); switchable to the guide's pure ranking; OQ-07 lists alternatives |
| G2 | No storage for decision log and update de-duplication | S02, S05, S11 | Two tables added (ADR-023, Proposed) |
| G3 | Wave sizing ignored pending replies | S07, S11 | Pending-aware formula with a config switch (DI-03) |
| G4 | Score semantics (donation vs confirmation) inconsistent with targets | S07 | Left open (DI-14); guide's rule kept; evaluation measures the effect |
| G5 | `is_morning` undefined for real requests | S07, S10 | Defined via deadline time (DI-12) |
| G6 | Location recommendation lacked rule factors, normalisation, a campaign dataset and a trained model | S12 | Full proposed design with a worked example (ADR-022) |
| G7 | Demo time compression conflicted with local clocks | S11 | Rule fixed: accelerated clock locally, wait division only on AWS demo |
| G8 | Campaign simulator effects had no numbers | S12 | Proposed constants added to 06 §3.4 |
| G9 | API invoked the agent through boto3 | S06, S19 | AgentTrigger port (DI-19) |
| G10 | Typed replies had no request mapping | S08 | Most recent open contact (DI-05) |
| G11 | Answers after booking or closure unspecified | S08 | Rules in 03 §5 (DI-06) |
| G12 | Self-reported last donation band never ages | S03 | `last_donation_band_at` (DI-07) |
| G13 | Recording a donation did not update the donor | S08 | Update `last_donation_date` and `past_donations` (DI-08) |
| G14 | `uvicorn` and `httpx` missing from requirements | S01 | `requirements-dev.txt` (DI-15) |

## 3. Remaining gaps an agent cannot resolve alone

1. **Reference data**: area list, coordinates and adjacency (OQ-08); centres and slots (OQ-11); campaign venues (OQ-12). Code and tests can use placeholders, but the demo needs real values.
2. **Texts**: consent wording and all Amharic messages and keywords (OQ-14).
3. **Medical values**: weight boundary (OQ-05) and the compatibility policy (OQ-06) must be confirmed by the blood bank or mentor.
4. **Cloud choices**: Region and Bedrock model (OQ-13).
5. **Product decisions**: hospital role (OQ-02), mixed strategy meaning (OQ-07), reconfirmation no-answer rule (OQ-10), quiet hours (OQ-20).
6. **Frontend testing**: only manual checklists, unless the team approves a test library.
7. **Schedule**: real dates for the build and demo (OQ-04).

## 4. Consistency checks performed

| Check | Result |
| --- | --- |
| Table fields in 04 match API fields in 05 | Consistent; API omits `phone`, `telegram_chat_id`, `full_name` by design (04 §8) |
| Enum values identical across 04, 05, slices | Consistent (`no_show` used in code; the guide's "no-show" noted) |
| Components in 02 match diagrams | Consistent; AgentTrigger added to ports table and contracts |
| Slice dependencies in 12, slices README and the diagram | Consistent |
| Technology choices | Only the approved stack; local additions use the standard library (sqlite3) or were already implied by the guide (uvicorn, httpx) |
| Every major feature has a build and test path | Yes: see the slice list; frontend tests are manual |
| Open decisions not disguised as specs | All marked [OPEN] or [PROPOSED] with defaults explicitly labelled |
| Diagrams render | All 16 Mermaid sources validated with mermaid-cli |
