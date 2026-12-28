# Demo on one laptop

About 10 minutes. Everything runs locally with simulated donors. The clock runs 60 times faster, so an hour passes in a minute. For installation see [SETUP_AND_RUN](../developer/SETUP_AND_RUN.md).

## Prepare (once)

The demo has its **own database and its own models** in `backend/var/demo/`. Your normal database, with any real Telegram registrations, is not touched.

> ⚠️ **Never run `reset-db` on the database with your real Telegram registrations.** It deletes them, and they cannot be restored. Without other settings that database is `backend/var/demlink.db`.

In `backend/`, with the virtual environment active. First point this terminal to the demo database. PowerShell:

```powershell
$env:SQLITE_PATH = "var/demo/demlink.db"
$env:MODEL_DIR   = "var/demo/models"
$env:CLOCK       = "accelerated"
```

On macOS or Linux use `export NAME=value` instead of `$env:NAME = "value"`.

Then create an empty demo database:

```powershell
python -m app.cli reset-db
```

It asks `Delete all data in var/demo/demlink.db?`. **Answer `y` only if the path contains `demo`.** If it shows `var/demlink.db`, answer `n` and set the three variables again. They are lost when you close the terminal.

Now fill it and train:

```powershell
python -m app.cli seed --donors 2000 --requests 200 --seed 42
python -m app.cli train-showup
python -m app.cli seed-campaigns
python -m app.cli train-campaign
python -m app.cli learn
```

| Command | What it does |
| --- | --- |
| `seed` | 2,000 simulated donors and 200 finished requests |
| `train-showup` | Trains the model that ranks donors. `seed-campaigns` needs it |
| `seed-campaigns` | 400 simulated past campaigns |
| `train-campaign` | Trains the campaign model, puts it in use and prints the comparison with the rules |
| `learn` | The weekly job. It trains both models again and saves the campaign recommendations for next week |

**Why 2,000 donors?** With 500 donors and seed 42 the Campaigns page can be empty: a rare type runs short, but no area has the 5 eligible donors that a campaign needs. With 2,000 donors there were 3 to 6 recommendations for every start date from 27 December 2026 to 4 January 2027. The size was chosen to make a useful demo. It does not prove that the model is good.

## Start

Three terminals. The first two need the variables from above.

| Terminal | Command |
| --- | --- |
| API | `uvicorn app.api.main:app --port 8000` |
| Agent and donors | `python -m app.cli run-scheduler --simulate-donors` |
| Dashboard | `npm run dev` in `dashboard/`, then open http://localhost:5173 |

Start the demo soon after `reset-db`: the fast clock keeps running from that moment.

## Show

1. **Registration.** In a fourth terminal (same variables): `python -m app.cli fake-donor --chat-id 1001`. Go through consent, blood type and area. With a real bot, use a phone instead.
2. **Urgent request.** Dashboard → New request → A+, 4 units, urgent, deadline tomorrow afternoon. The target is about 1.4 to 1.6 times the units, because some donors will not come. The factor is learned from past requests.
3. **Approval.** Nobody has been contacted yet. Open the proposed wave, look at scores and reasons, approve.
4. **Progress.** Answers arrive by themselves. Look at the decision log: every step of the agent has one sentence.
5. **Unclear replies.** Some simulated donors write instead of tapping. Resolve one as staff.
6. **Booked.** Later donors are on standby. At 18:00 of the demo clock all are asked again. When one cancels, a standby donor takes the place, and the log shows it.
7. **Outcomes.** After the appointment, record donated, deferred or no-show. The request is completed.
8. **Learning.** Model page → Retrain now. Show the AUC next to the baseline.
9. **Campaigns.** The newest campaign model makes every recommendation. Show the area, the expected donations and the reason. Open "Compare with the rule score" and explain that the rules are for comparison only. Accept one with a place and reject another. Then open the Models page: it shows whether the model passed the comparison. Say that all numbers come from simulated data.

**Which blood type?** Take A+ or O+. Only about 3 in 100 simulated donors have O−, so the agent often has to widen the search area. That is worth showing as a second example. If too few donors confirm, it asks staff.

## If something goes wrong

| Problem | Do this |
| --- | --- |
| Nothing happens after approval | Is the second terminal running, with the same variables? |
| "Deadline must be at least 1 hour from now" | The demo clock is ahead of the real one. The form shows the demo time |
| The campaign page is empty | If it says "No campaign model is trained yet", run `train-campaign` and choose "Calculate again". Otherwise no blood type runs short, or no area has 5 eligible donors of the type that does. Check that you used the `seed` command above, and choose "Calculate again" |
| Start again | In a terminal with the three demo variables: repeat everything from `reset-db` on. Read the path before you answer `y`. Then restart the API and the scheduler |
| No time for a live demo | `python -m app.cli simulate-request --blood-type A+ --units 4 --urgency urgent --auto-approve` prints the whole story in seconds |
