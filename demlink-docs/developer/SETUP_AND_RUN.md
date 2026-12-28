# Setup and run

## 1. Install (once)

You need Python 3.12, Node.js 20.19 or newer, and Git.

**Windows (PowerShell)**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt -r learning/requirements.txt
python -m pytest -q

cd ..\dashboard
npm ci
Copy-Item .env.example .env.local
```

**macOS or Linux**

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt -r learning/requirements.txt
python -m pytest -q

cd ../dashboard
npm ci && cp .env.example .env.local
```

All settings have a default for local use. Copy `backend/.env.example` to `backend/.env` only if you want to change one.

**You had an older DemLink database?** If DemLink says that it "was created by another DemLink version", the tables changed. Stop all DemLink programs and copy `backend/var/demlink.db` to a safe place first. `python -m app.cli reset-db` then creates an empty database.

> ⚠️ **Never run `reset-db` on the database with your real Telegram registrations.** It deletes them, and they cannot be restored. Without other settings that database is `backend/var/demlink.db`. To try simulated data, use the separate demo database from [demo-local](../docs/demo-local.md).

## 2. Fill it with simulated data

This is for a **new, empty** database. `seed` refuses to run when donors already exist. In that case use the separate demo database from [demo-local](../docs/demo-local.md), and do not reset yours.

In `backend/`, with the environment active:

```bash
python -m app.cli init-db
python -m app.cli seed --donors 2000 --requests 200 --seed 42
python -m app.cli train-showup
python -m app.cli seed-campaigns
python -m app.cli train-campaign
python -m app.cli learn
```

`train-campaign` trains the campaign model and puts it in use. `learn` runs the whole weekly job: it trains both models again and saves the recommendations for next week. Why 2,000 donors: [AI_ML_GUIDE](AI_ML_GUIDE.md) section 4.

**You updated DemLink and want to keep your data?** Run only `python -m app.cli train-campaign`, restart the API, and choose "Calculate again" on the Campaigns page.

## 3. Start it

Three terminals:

| # | Folder | Command |
| --- | --- | --- |
| 1 | `backend` | `uvicorn app.api.main:app --reload --port 8000` |
| 2 | `backend` | `python -m app.cli run-scheduler --simulate-donors` |
| 3 | `dashboard` | `npm run dev` |

Open http://localhost:5173. The API describes itself at http://localhost:8000/docs.

With `--simulate-donors` the invented donors answer by themselves. They take their time, as people do. To see everything quickly, use the fast clock from [demo-local](../docs/demo-local.md).

To see the dashboard as hospital staff, set `VITE_DEV_USER=hana:hospital_staff` in `dashboard/.env.local` and restart `npm run dev`.

## 4. The fastest look at everything

```bash
python -m app.cli simulate-request --blood-type A+ --units 4 --urgency urgent --auto-approve
```

Plays one request with simulated donors in a few seconds and prints every decision. It works on a copy, so your data does not change.

## 5. Talk to the bot

**Without Telegram:** `python -m app.cli fake-donor --chat-id 1001`

**With Telegram:** create a bot with [@BotFather](https://t.me/BotFather). Put its token into `backend/.env`:

```
MESSENGER=telegram
TELEGRAM_BOT_TOKEN=...
```

Then start `python -m app.adapters.telegram.polling` in one more terminal and restart the API and the scheduler. Never commit `.env`, and never send the token to anyone.

## 6. All commands

`python -m app.cli --help` lists them. Most used:

| Command | What it does |
| --- | --- |
| `init-db`, `seed` | Create the database, add simulated data |
| `reset-db` | **Deletes everything** in the database, also real registrations |
| `train-campaign` | Train the campaign model. It is used at once |
| `tick` | Run the agent once for everything that is due |
| `run-scheduler` | The same, all the time |
| `recommend --week 2027-W03` | Campaigns for one week |
| `learn` | The weekly job |
| `model-rollback --kind showup` | Back to the previous model |

## 7. On AWS

Not needed for anything above. Follow the runbooks in this order: [account and deployment](../docs/runbooks/aws-account-setup.md), [Telegram webhook](../docs/runbooks/telegram-webhook.md), [demo stage](../docs/runbooks/demo-stage.md).

## 8. Common problems

| Message | Solution |
| --- | --- |
| "was created by another DemLink version" | Copy the database file first, then `python -m app.cli reset-db`. It deletes all data, also real registrations |
| "No campaign model is trained yet" | `python -m app.cli train-campaign`, then "Calculate again". It needs at least 50 past campaigns (`seed-campaigns`) |
| "There is no show-up model yet" | `python -m app.cli train-showup`. If its model is "not in use", the simulated data was unlucky: use the demo data from section 2 in an empty database |
| "The DemLink API cannot be reached" | Start terminal 1, and check `VITE_API_URL` |
| Requests do not move | Start terminal 2 |
| Port 5173 is in use | Close the other Vite. The API accepts only this port |
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope Process Bypass`, then again |
| "at least 200 rows are needed" (or similar) when training | Seed more requests |
