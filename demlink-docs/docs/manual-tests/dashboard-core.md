# Manual test: dashboard core (S13)

How to prepare: seed the database, start the API, the scheduler with `--simulate-donors`, and the dashboard (see `developer/SETUP_AND_RUN.md`).

Last run: 25 December 2026, in Chrome through a browser script, against the local API with an accelerated clock and 1,000 simulated donors.

| # | Step | Expected | Result |
| --- | --- | --- | --- |
| 1 | Open the start page | The request list shows with status and deadline | Passed |
| 2 | Filter by "Fully booked" when there are none | A friendly empty message | Passed |
| 3 | Create a request with a deadline in the past | "The deadline must be at least 1 hour from now." | Passed |
| 4 | Create an urgent O+ request for 4 units | The request opens, target 8, waiting for approval | Passed |
| 5 | Stay on the detail page while the agent works | Waves and confirmations appear without a reload | Passed |
| 6 | Cancel a request with a reason | Status Cancelled, the reason is shown | Passed |
| 7 | Switch to the hospital user | No cancel button, no bank menu | Passed |
| 8 | Open a bank page as hospital user | "Page not found" | Passed |
| 9 | Stop the API and reload | "The DemLink API cannot be reached." | Passed |
| 10 | Open the page on a phone width (390 px) | No sideways scrolling of the page | Passed |
| 11 | Sign in with Cognito | The sign-in form shows, then the list | Not tested, needs a real user pool (S18) |
