# Manual test: dashboard operations (S14)

Same preparation and run as [dashboard-core](dashboard-core.md). Campaigns also need `train-showup`, `seed-campaigns` and `train-campaign`.

| # | Step | Expected | Result |
| --- | --- | --- | --- |
| 1 | Open "Review the first donors" of an urgent request | Donors with area, score and reasons | Passed |
| 2 | Approve the donors | A dialog asks first, then invitations are sent | Passed |
| 3 | Approve the same request again (API call) | 409 `INVALID_STATE` | Passed |
| 4 | Count an unclear reply as Yes | The row disappears, the donor gets time buttons | Passed |
| 5 | Record the outcome of every booking | "This request is completed" with the donated units | Passed |
| 6 | Calculate campaigns again | Recommendations "Ranked by model" with reasons, and the rule score for comparison | Passed again on 27 December 2026 |
| 7 | Accept with a place, reject another one | Status and place are shown | Passed |
| 8 | Record a result before the campaign day | "The campaign has not taken place yet" | Passed |
| 9 | Record a result after the campaign day | Status Done with the number | Passed in `test_api_campaigns.py`, not in the browser |
| 10 | Open the model page | Metrics, AUC chart, versions, simulated-data label | Passed |
| 11 | Retrain now | A new version appears | Passed (7 seconds) |
| 12 | Open Campaigns without a trained campaign model and calculate again | "No campaign model is trained yet", no ranking by rules | Passed on 27 December 2026 |
