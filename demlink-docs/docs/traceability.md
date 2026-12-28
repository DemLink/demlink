# Traceability: requirements and their tests

Test names are shortened: `test_waves: size_limits` means `test_size_limits` in `backend/tests/unit/test_waves.py`. Files that are not in `unit/` are marked (i) for `integration/` or (e2e). "Manual" points to the checklists in [manual-tests](manual-tests/). `full_flow` (e2e) touches almost every row and is named only where it is the main proof.

## Registration

| Requirement | Proof |
| --- | --- |
| FR-REG-01 to 05, 08 (steps, consent, buttons, review) | `test_registration`: full_registration, not_opted_in_before_confirmation, resume_at_the_same_step, edit_restarts_from_the_name, bad_birth_date_repeats_the_question, contact_of_another_person_is_rejected |
| FR-REG-06, 07 (STOP and START) | `test_registration`: stop_and_start; `test_send_wave` (i): stop_after_ranking_is_respected; `test_responses`: stop_reminds_a_booked_donor |
| FR-REG-09 (English and Amharic) | `test_registration`: amharic_falls_back_to_english. **Not met yet:** the Amharic texts are not written, so the bot answers in English (OQ-14) |

## Requests

| Requirement | Proof |
| --- | --- |
| FR-REQ-01 | `test_api_requests` (i): create_urgent_request, create_normal_request_as_hospital, invalid_requests |
| FR-REQ-02 | `test_rules`: confirm_target_and_buffer_factor |
| FR-REQ-03 | `test_agent_flow` (i): urgent_request_from_proposal_to_reconfirmation; `test_api_requests` (i): approve_once, bank_staff_only |
| FR-REQ-04 | `test_api_requests` (i): cancel; `test_agent_flow` (i): cancelled_request_stops_everything |
| FR-REQ-05 | `test_api_requests` (i): proposed_wave_and_progress; Manual: dashboard-core |
| FR-REQ-06 | `test_agent_flow` (i): escalation_and_deadline, cancellation_without_standby_reopens_the_request; `test_booking`: outcomes_update_donor_and_complete_the_request |

## Recruitment

| Requirement | Proof |
| --- | --- |
| FR-RCT-01 | All of `test_rules` and `test_compatibility`; `test_send_wave` (i): stop_after_ranking_is_respected |
| FR-RCT-02 | `test_ranking`: nearest_first_without_model_and_stable_order; `test_predict`: baseline_without_model |
| FR-RCT-03 | `test_waves`: worked_example_of_the_guide, size_limits, effective_missing |
| FR-RCT-04 | `test_waves`: explore_share_and_low_history, maximum_also_holds_with_exploration |
| FR-RCT-05 | `test_timing`: check_interval_and_deadline_limit |
| FR-RCT-06 | `test_agent_flow` (i): escalation_and_deadline |
| FR-RCT-07 | `test_agent_flow` (i): search_area_grows_until_donors_are_found, nobody_left_is_reported_once |
| FR-RCT-08 | `test_booking`: first_answers_become_primary; `test_responses`: late_yes_becomes_standby |
| FR-RCT-09 | `test_booking`: reconfirmation_is_sent_once, promotion_picks_the_best_standby_once; `test_responses`: primary_cancels_and_standby_takes_over; `test_timing`: reconfirmation_time |
| FR-RCT-10 | `test_explanations` (all); `full_flow` (e2e) checks propose, send_wave, book, reconfirm and promote_standby in the log |

## Donor responses

| Requirement | Proof |
| --- | --- |
| FR-RSP-01 | `test_responses`: yes_then_slot, repeated_taps_change_nothing |
| FR-RSP-02 | `test_interpretation` (all); `test_responses`: typed_yes_and_no, typed_maybe_goes_to_staff, later |
| FR-RSP-03 | `test_api_donor_answers` (i): unclear_reply_from_message_to_resolution; Manual: dashboard-ops |
| FR-RSP-04 | `test_router`: repeated_update_has_one_effect |
| FR-RSP-05 | `test_responses`: late_yes_becomes_standby, closed_request, answer_after_the_outcome_changes_nothing |

## Outcomes and learning

| Requirement | Proof |
| --- | --- |
| FR-LRN-01 | `test_booking`: outcomes_update_donor_and_complete_the_request; `test_api_donor_answers` (i): bookings_and_outcomes |
| FR-LRN-02 | `test_train_showup`: promotion_depends_on_the_current_model, little_data_never_replaces_a_model; `test_learning_job` (i) |
| FR-LRN-03 | `test_learned_buffer` (all) |
| FR-LRN-04 | `test_forecasting` (all) |
| FR-LRN-05 | `test_learning_job` (i): retrain_only_in_demo_mode |
| FR-LRN-06 | `test_learning_job` (i): metrics_endpoint; Manual: dashboard-ops |

## Campaign locations

| Requirement | Proof |
| --- | --- |
| FR-LOC-01 | `test_api_campaigns` (i): recommendations_come_from_the_model, no_shortage_no_recommendation |
| FR-LOC-02 | `test_api_campaigns` (i): ineligible_donors_do_not_count. The M1 sum itself has no test of its own since it stopped ranking |
| FR-LOC-03 | `test_campaign_rules`: worked_example, equal_values_count_half; `test_api_campaigns` (i): no_model_is_said_openly |
| FR-LOC-04 | `test_campaign_model` (all); `test_api_campaigns` (i): recommendations_come_from_the_model, without_a_model_earlier_proposals_stay; `test_learning_job` (i): a_weaker_campaign_model_is_still_used |
| FR-LOC-05 | `test_api_campaigns` (i): decision_and_result, rejected_stays_rejected, errors_and_roles; `full_flow` (e2e) |
| FR-LOC-06 | `test_api_campaigns` (i): recommendations_come_from_the_model, rule_facts_are_not_given_as_reasons_of_the_model; Manual: dashboard-ops |

## Staff access

| Requirement | Proof |
| --- | --- |
| FR-AUTH-01 | `test_cognito_auth` (all, with locally signed tokens). **Not proven:** sign-in against a real user pool |
| FR-AUTH-02 | `test_api_requests` (i): bank_staff_only; `test_cognito_auth`: user_without_a_group_gets_no_role |
| FR-AUTH-03 | `test_config`: settings_dev_auth_guard; `test_api_requests` (i): dev_sign_in_is_impossible_outside_local |

## Quality requirements

| Requirement | Proof |
| --- | --- |
| NFR-01 cost | Capacity plan in the AWS runbook. **Not proven:** nothing has run on AWS |
| NFR-02 speed | Dashboard polling seen in the browser test. **Not measured:** answer time of the bot on AWS |
| NFR-03 reliability | `test_interpretation`: unusable_answers_fall_back_to_keywords; `test_predict`: damaged_model_falls_back_to_baseline; `test_send_wave` (i): blocked_and_failed_messages; `test_agent_flow` (i): error_is_logged_and_retried_then_staff_take_over |
| NFR-04 correctness | `test_rules`; `test_simulator`: history_respects_the_real_rules |
| NFR-05 explainability | `test_predict`: reasons_are_true_and_never_mention_age |
| NFR-06 privacy | `test_router`: logs_contain_no_name_or_phone; `test_api_requests` (i): no_personal_data_in_responses, hospital_staff_never_see_donor_ids; `test_interpretation`: only_reply_type_and_date_leave_the_system |
| NFR-07 security | `test_webhook_app` (i): wrong_secret_is_refused; `test_cognito_auth`; `test_telegram_adapter`: token_never_reaches_logs_or_errors; `sam validate --lint` for the template |
| NFR-08 usability | `test_registration`: all_buttons_fit_the_telegram_limit. **Open:** Amharic texts |
| NFR-09 maintainability | `test_architecture`; `test_rules`: rules_respect_yaml_override |
| NFR-10 portability | The whole default suite runs offline |
| NFR-11 scalability | By design only. The largest simulated run had 1,000 donors |
| NFR-12 auditability | `test_booking` (outcome with user); `test_api_requests` (i): cancel; `full_flow` (e2e) |
