# AI and ML guide

## 1. Where AI is used, and where not

| Question | Answered by |
| --- | --- |
| May this person be contacted? | Fixed rules. **Never a model** |
| Who is most likely to come? | Show-up model (logistic regression) |
| How many to invite, when to stop? | Fixed policy of the agent |
| What does "ewo" mean? | Language model, or keyword rules |
| How many extra donors do we need? | Average from past requests |
| Where to hold a campaign? | Campaign model (Poisson regression). Staff accept or reject. A rule score is shown for comparison only |

## 2. The show-up model

**Question:** if we invite this donor now, will they donate? The score is between 0 and 1.

**Eight features**, all known at the moment of sending: distance, past donations, past yes rate, past no-show rate, days since last contact, urgent, deadline in the morning, age.

**Label:** 1 if the donor donated, else 0. Three groups are left out, because their label would be wrong: donors on standby who were never needed, messages that never arrived, requests that did not finish.

**Split by time.** The older 80% train, the newest 20% test. A random split would let the model learn from the future.

**In use only if better.** A new model replaces the current one if its AUC on the test part is not lower. Without a model, the nearest donors come first.

### Results (simulated data)

| Data | AUC model | AUC nearest first |
| --- | --- | --- |
| 1,000 donors, 300 requests, seed 42 | 0.620 | 0.573 |
| seed 7 | 0.628 | 0.605 |
| seed 11 | 0.598 | 0.553 |
| 500 donors, 200 requests, seed 42 | 0.634 | 0.568 |

AUC is the chance that a donor who came has a higher score than one who did not. 0.5 is guessing, 1.0 is perfect. **0.62 is modest.** Simulated donors decide partly by chance and by a hidden reliability that the model can only guess from past answers, so a much higher value would be suspicious.

The no-show rate has almost no weight in the trained model. Few donors have enough past bookings to show a pattern.

## 3. The policies compared

`python -m learning.evaluate` plays the same 100 new requests with the same 1,000 donors under three policies. Mean of the seeds 7, 8 and 9 (300 requests per policy):

| | Nearest first | Model | Model + new donors |
| --- | --- | --- | --- |
| Donors per 10 messages | 3.17 | 3.09 | **3.35** |
| Requests with enough donations | **87%** | 82% | 83% |
| Minutes until fully booked | 107 | **47** | 57 |
| Donation rate of the best-scored donors | 0.31 | 0.31 | 0.34 |
| Donation rate of new donors | – | – | 0.13 |

How to read this honestly:

- **Clear gain:** with the model a request is fully booked in about half the time. All three seeds agree.
- **Small gain:** the mixed policy needs about 5% fewer messages per donation. The model **alone** is not better than nearest-first here.
- **A cost:** fewer requests get all their units. The two model policies also use the learned buffer (about 1.5), and the baseline uses the fixed 2.0. A smaller buffer saves messages but leaves less reserve. If filling every request matters most, raise the minimum buffer.
- **The goal of 90% filled requests was not reached** by any policy on average. The simulated city has few donors of rare types, and staff help is not simulated.

All of this is simulated. It shows that the method works, not how real donors behave.

## 4. Campaign recommendations

**The newest trained campaign model (M2) makes every recommendation**, whether or not it did better than the simpler methods in its test ([ADR-022](../docs/adr/ADR-022-location-recommendation-rule-based-baseline-and-poisson-camp.md)). Two simpler methods are calculated for comparison:

| | Idea | Role |
| --- | --- | --- |
| M2 | Poisson regression, trained on past campaigns | Chooses area, day and time, and predicts the donations |
| R | Weighted score of five factors. Easy to explain | Comparison only. Shown under each recommendation |
| M1 | Add up the show-up scores of all suitable donors in the area | Comparison in training. Also one input of M2 |

**The rules never replace the model.** Every training run stores whether M2 passed the comparison: it finds the best area at least as often as R, and its mean error is smaller than that of M1. The Models page shows the result. It is a note about quality and does not decide whether the model is used.

**No trained model.** Then there are no recommendations. The Campaigns page, the API and the command line say "No campaign model is trained yet". Training needs at least 50 past campaigns. Recommendations that were saved earlier stay as they are.

**An older model that was saved as "not in use"** (before 27 December 2026) does not become active by itself. Run `train-campaign` once.

**Staff decide.** Blood bank staff accept or reject each recommendation. A decision is final and is stored with the user and the time. After an accepted campaign, staff record how many people donated, and the next training uses that number. Nothing is scheduled automatically.

### How good is it? (simulated data)

Every number here comes from **simulated** donors and campaigns. The model learns turnout from a formula that we wrote, so nothing here says how accurate it is with real donors.

500 donors, 200 requests and 400 campaigns, clock at 27 December 2026. "Best area" is the share of test weeks in which the first choice had the highest turnout:

| Seed | Best area: R | Best area: M1 | Best area: M2 | Mean error: M1 | Mean error: M2 | Passed? |
| --- | --- | --- | --- | --- | --- | --- |
| 42 | 64% | 64% | 64% | 0.97 | 0.94 | Yes |
| 8 | 55% | 64% | 64% | 1.11 | 1.06 | Yes |
| 4 | 45% | 45% | 64% | 0.92 | 0.90 | Yes |
| 2 | 55% | 55% | 73% | 0.94 | 0.97 | No |
| 3 | 45% | 64% | 64% | 0.99 | 1.03 | No |
| 11 | 45% | 55% | 36% | 0.79 | 0.74 | No |
| **Mean** | **52%** | **58%** | **61%** | **0.95** | **0.94** | 3 of 6 |

Seeds 1 and 7 are missing: their show-up model was not good enough to be used, and `seed-campaigns` needs one.

With the demo data (2,000 donors, seed 42) M2 found the best area in 55% of the test weeks, M1 in 36% and R in 27%. The mean error was 2.04 donations for M2 and 2.10 for M1.

How to read this honestly:

- **The advantage is small and not certain.** Each run has only about 11 test weeks. With seed 11, M2 found the best area less often than the rules.
- **A weaker model is used too.** That is the price of always using the newest one, so staff review matters.
- **Turnout is mostly chance.** With 500 donors a campaign brings only 1 to 2 donors, and 400 campaigns contain little to learn from.
- **It often suggests the same time for every area.** M2 learns one general effect of weekend and morning, not one per area. In the demo data every recommendation is for Sunday 09:00.
- **`model-rollback --kind campaign`** returns only to a version that passed the comparison. That older version is used until the next training.

### When the list is empty although a model exists

A type is recommended only when it is expected to run short (forecast demand minus the usual donations) and at least one area has 5 eligible donors of it. With 500 donors and seed 42, O− ran short on 27 December 2026, but no area had 5 eligible O− donors. The empty list was correct. The result also depends on the date.

The demo therefore uses 2,000 simulated donors. This size was chosen because it gave 3 to 6 recommendations for every start date from 27 December 2026 to 4 January 2027. It makes a useful demo, but it is not evidence that the model is good.

## 5. Typed replies

The language model gets the reply text between fixed marks and must return JSON. The code checks the schema and does not trust the model. On 48 sample replies the **keyword rules alone** reach 67% (Amharic 88%, English 52%, mixed 75%). They never mistake a yes for a no or the other way round. What they do not understand goes to staff.

The goal of 85% is meant for Bedrock. **It has not been measured**, because there was no AWS account: `python -m learning.eval_classifier --provider bedrock`. The Amharic samples also need a check by a fluent speaker.

## 6. The learned buffer

Booked donors divided by those who donated, per centre and urgency, between 1.2 and 2.5, and only with 20 past bookings or more. On simulated data: between 1.4 and 1.55 for both, depending on the data.

## 7. The simulator, and why its data can be used

- Every donor has a **hidden** reliability and favourite time of day. The probability to come follows a documented formula ([06 section 5](../docs/06-ai-ml.md)).
- These hidden values are saved in a separate file and never reach the features. A test checks this.
- The past is played day by day with the real rules, so nobody is invited twice in 7 days or donates twice in 90.
- Features are calculated only from earlier events. A second, independent calculation in the tests confirms it.
- The same seed always gives the same data.

**The limit:** the model learns the formula that we wrote. Blood type shares are rough assumptions (OQ-22), and real behaviour will differ. Before any real use, the model must be trained and judged on real data.

## 8. Commands

```bash
python -m app.cli train-showup            # from var/history.csv
python -m app.cli seed-campaigns          # once, simulated past campaigns
python -m app.cli train-campaign          # the new model is used at once
python -m app.cli recommend               # campaigns for next week
python -m app.cli learn                   # the whole weekly job
python -m app.cli model-rollback --kind showup
python -m learning.evaluate --requests 100 --seed 7
python -m learning.eval_classifier
```

The notebooks in `backend/notebooks/` explain both models step by step, with charts.
