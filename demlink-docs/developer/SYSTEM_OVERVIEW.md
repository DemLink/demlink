# System overview

Start here. This page says what DemLink does, who uses it and how the parts fit together. The other pages go deeper:

| Read | When you want to |
| --- | --- |
| [SYSTEM_WORKFLOW](SYSTEM_WORKFLOW.md) | follow a blood request step by step |
| [DATA_FLOW](DATA_FLOW.md) | know what is stored where, and who changes it |
| [AI_ML_GUIDE](AI_ML_GUIDE.md) | understand the models, the simulator and the results |
| [TECH_STACK](TECH_STACK.md) | know which tools are used and why |
| [CODEBASE_GUIDE](CODEBASE_GUIDE.md) | find or change code |
| [SETUP_AND_RUN](SETUP_AND_RUN.md) | install and start it |
| [TESTING_GUIDE](TESTING_GUIDE.md) | run or write tests |
| [IMPLEMENTATION_STATUS](IMPLEMENTATION_STATUS.md) | know what really works, and what was never tried |

## The problem

A blood bank that runs short has to find donors fast: the right blood type, allowed to donate, close enough, and likely to come. Calling through a list is slow. Messaging everyone wears donors out.

## What DemLink does

1. Donors register once through a Telegram bot.
2. Staff enter what they need: type, units, deadline.
3. The system picks donors who pass fixed safety rules and orders them by how likely they are to come.
4. It invites them in small waves and books times until enough have confirmed, plus a few extra because some will not come.
5. Staff record who donated. The system learns from that.
6. Every week its campaign model suggests where a donation campaign would help most. Staff accept or reject.

**DemLink finds potential donors. It never decides that someone may donate.** Blood bank staff do that, after a medical check.

## Who uses it

| Person | Uses | Can do |
| --- | --- | --- |
| Donor | Telegram | Register, answer, choose a time, stop at any moment |
| Hospital staff | Dashboard | Create requests, see their progress |
| Blood bank staff | Dashboard | Also approve urgent waves, resolve unclear replies, record outcomes, decide on campaigns |

## The parts

```mermaid
flowchart LR
  Donor((Donor)) <--> Bot[Telegram bot]
  Staff((Staff)) <--> Dash[Dashboard]
  Dash <--> API[Staff API]
  Bot --> Services[Services: rules, ranking, booking]
  API --> Services
  Agent[Agent] --> Services
  Timer[Scheduler] --> Agent
  Services --> DB[(Database)]
  Learn[Weekly learning job] --> DB
  Learn --> Models[(Models)]
  Models --> Services
```

| Part | Job |
| --- | --- |
| Bot | Turns Telegram messages into calls to the services |
| Staff API | The same for the dashboard, and checks who may do what |
| Services | All the rules of the domain. Used by everyone else |
| Agent | Wakes up, looks at a request, does the next useful thing, plans its next wake-up |
| Learning job | Trains the models, learns the safety buffer, forecasts demand |

## Three ideas to remember

**Rules first, model second.** Fixed rules decide who may be contacted. The model only sorts the people who passed. No language model takes part in any decision. It only reads typed replies, and may rephrase an explanation.

**A buffer and a standby list.** For 4 units the system confirms 6 donors (8 if urgent), or a number learned from past requests. Whoever says yes after that is on standby and moves up when someone cancels.

**The same code on a laptop and on AWS.** The services do not know if their data is in SQLite or DynamoDB. One file, `container.py`, chooses. That is why everything could be built and tested without an AWS account.
