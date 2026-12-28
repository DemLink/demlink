# 10. Local development and setup

The team decided to build and test the core application locally first and add AWS step by step. Nothing in slices S01 to S16 requires an AWS account.

## 1. What runs where

| Component | Fully local? | Needs external service? | Local stand-in |
| --- | --- | --- | --- |
| Rules, ranking, waves, recruitment, booking, agent policy | Yes | No | - |
| Data store | Yes | No | SQLite file (`var/demlink.db`) |
| Scheduler | Yes | No | `LocalScheduler` + `cli tick` / `cli run-scheduler` |
| Clock | Yes | No | `AcceleratedClock` for demos, `FakeClock` for tests |
| Show-up and campaign models | Yes | No | Files in `var/models/` |
| Simulator, training, evaluation | Yes | No (Colab optional) | - |
| Staff API | Yes | No | uvicorn |
| Dashboard | Yes | No | Vite dev server with `DevAuth` |
| Telegram bot | Partly | Telegram (for real phones) | `FakeDonorDriver` CLI (no Telegram) or polling runner with a dev bot (internet needed, no public URL needed) |
| LLM interpretation | Partly | Bedrock (AWS) | `FakeLLM` keyword rules |
| Cognito login | No | AWS | `DevAuth` |
| Webhook mode | No | Public HTTPS URL | Polling runner instead |

## 2. Prerequisites

| Tool | Version | Check |
| --- | --- | --- |
| Git | any recent | `git --version` |
| Python | 3.12 | `python --version` |
| Node.js | 20 or newer | `node --version` |
| VS Code (or Antigravity) | - | - |
| Telegram app | - | Only for the polling runner |
| Docker | optional | Only later for the learning-job image (S20) |

AWS CLI and SAM CLI are not needed until S17.

## 3. First-time setup

```bash
git clone <repo-url> demlink && cd demlink
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt -r learning/requirements.txt
cp .env.example .env                 # edit values if needed
python -m app.cli init-db            # creates var/demlink.db with all tables
python -m app.cli seed --donors 2000 --requests 200 --seed 42
pytest -q
```

## 4. Environment configuration (`backend/.env.example`)

```bash
# --- general ---
STAGE=local                      # local | dev | demo
DEMO_MODE=true                   # enables accelerated clock and /model/retrain
TIMEZONE=Africa/Addis_Ababa
LOG_LEVEL=INFO

# --- adapters (local defaults) ---
STORE=sqlite                     # sqlite | dynamodb
SQLITE_PATH=var/demlink.db
MESSENGER=console                # console | telegram
SCHEDULER=local                  # local | eventbridge
LLM_PROVIDER=fake                # fake | bedrock
MODEL_STORE=file                 # file | s3
MODEL_DIR=var/models
CLOCK=system                     # system | accelerated
CLOCK_FACTOR=60                  # with CLOCK=accelerated: 1 real second = 60 simulated seconds
AUTH_MODE=dev                    # dev | cognito

# --- Telegram (only when MESSENGER=telegram) ---
TELEGRAM_BOT_TOKEN=replace-me
TELEGRAM_WEBHOOK_SECRET=replace-me

# --- AWS (only from S17) ---
# see backend/.env.example, which is the complete and current list
```

Rules: `.env` is git-ignored; never commit real values; `container.py` refuses `AUTH_MODE=dev` unless `STAGE=local`.

Dashboard `dashboard/.env.local`:

```bash
VITE_API_URL=http://localhost:8000
VITE_AUTH_MODE=dev               # dev | cognito
VITE_DEV_USER=alice:bank_staff
VITE_USER_POOL_ID=
VITE_USER_POOL_CLIENT_ID=
```

## 5. Seed data

| Command | Effect |
| --- | --- |
| `python -m app.cli init-db` | Create tables (idempotent) |
| `python -m app.cli reset-db` | Delete and re-create the database in `SQLITE_PATH`, by default `var/demlink.db` (asks for confirmation; `--yes` to skip). **Never use it on a database with real Telegram registrations.** For demos use the [separate database](demo-local.md) |
| `python -m app.cli seed --donors 2000 --requests 200 --seed 42` | Simulated donors (registered, opted in) and finished past requests with contacts, bookings and outcomes; writes `var/history.csv` |
| `python -m app.cli seed-campaigns --campaigns 400 --seed 42` | Simulated campaign history; writes `var/campaigns.csv` |
| `python -m app.cli add-test-donor --chat-id <your id> --blood-type O-` | Registers you (real chat ID) so you receive wave messages from your dev bot |

## 6. Running the application locally

Open three terminals (all inside `backend/` with the venv active), plus one for the dashboard.

```bash
# 1. Staff API
uvicorn app.api.main:app --reload --port 8000      # docs at http://localhost:8000/docs

# 2. Scheduler loop (runs due agent wake-ups every 5 seconds)
python -m app.cli run-scheduler

# 3a. Bot without Telegram (type as a fake donor)
python -m app.cli fake-donor --chat-id 1001
#    commands inside: /start, tap <callback_data>, text <message>, contact <phone>

# 3b. Or bot with a real dev bot (polling)
python -m app.adapters.telegram.polling            # requires MESSENGER=telegram and no webhook set

# 4. Dashboard
cd ../dashboard && npm install && npm run dev      # http://localhost:5173
```

Polling note: Telegram delivers updates either by webhook or by `getUpdates`, never both. If a webhook was set for the dev bot, run `curl https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/deleteWebhook` before polling. The polling runner calls `deleteWebhook` only if started with `--force-delete-webhook`.

## 7. Other useful commands

| Command | Purpose |
| --- | --- |
| `python -m app.cli tick` | Run due scheduled jobs once |
| `python -m app.cli simulate-request --blood-type O- --units 4 --urgency urgent` | Run a request end to end with simulated donors answering automatically |
| `python -m app.cli train-showup` | Train the show-up model from `var/history.csv` and save it to `var/models/` |
| `python -m app.cli train-campaign` | Train the campaign model and put it in use. Prints the comparison with the rules |
| `python -m app.cli learn` | Run the full weekly learning job locally |
| `python -m app.cli recommend --week 2027-W02` | Generate location recommendations. Needs a trained campaign model |
| `python -m learning.evaluate --requests 100 --seed 7` | Compare the recruiting policies |
| `python -m learning.eval_classifier` | Check how well typed replies are understood |
| `python -m app.cli model-rollback --kind showup` | Go back to the previous model |
| `python -m app.cli run-scheduler --simulate-donors` | Scheduler, and the seeded donors answer by themselves |

## 8. Replacing local adapters with AWS later

| Port | Switch | When |
| --- | --- | --- |
| Store | `STORE=dynamodb` | S17 |
| Messenger | `MESSENGER=telegram` (local polling first; webhook on AWS in S18) | S05 / S18 |
| Auth | `AUTH_MODE=cognito` | S18 |
| LLM | `LLM_PROVIDER=bedrock` | S19 (can be tried locally with AWS credentials) |
| Scheduler | `SCHEDULER=eventbridge` | S19 |
| Model store | `MODEL_STORE=s3` | S19 / S20 |

Core code does not change when switching; only `container.py` picks different adapters.

## 9. Folder hygiene

`.gitignore` must include: `.venv/`, `var/`, `.env`, `dashboard/.env.local`, `dashboard/node_modules/`, `dashboard/dist/`, `.aws-sam/`, `__pycache__/`, `*.ipynb_checkpoints`.
