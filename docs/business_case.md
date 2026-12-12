# Executive Summary

Busy households spend time choosing dinner and working out what they still need to buy. I built the Meal Ideas app to search a recipes, match food on hand, and make a shopping checklist, with optional chat and a dinner proposal agent. I used the data views on seven evenings with a one-minute median decision time, but weekly savings remain unproven and chat accuracy fell in the latest evaluation. The pilot uses free hosting and API recipe access, and tests recorded $0 in inference cost under free-tier limits, with account billing still to verify. I recommend a limited pilot of the catalog and checklist, with chat optional pending better benchmark results and the agent experimental pending evidence of household value.

## Problem and workflow

We wanted a simpler means of determining what to have for dinner, check what we have, and work out what to buy. Meal Ideas lets people search the recipe catalog, match pantry ingredients, and check off items on a recipe's shopping list. People still decide what suits the household and handle any purchases. [Implementation Brief](implementation_brief.md); [App verification](app_verification.md)

## Should this use AI?

- **No new technology.** Keep the family shortlist and pantry check as the comparison. Two app visits were for meals planned in advance, and one was for a meal kit the household already had. [Usage log](usage_log.md)
- **Data and SQL.** The data views were used on all seven visits and were the only feature used on six. The verified catalog contained 790 recipes, and I still wanted more variety during one logged search. Recipe count alone does not tell us how many options will suit a household. [Usage log](usage_log.md); [App verification](app_verification.md)
- **Chatbot and agent.** One visit used chat and the views together and ended in a dinner choice. Their individual contributions are unknown. The deterministic agent passed its tests, including expected declines, with zero model calls and no logged household use. [Usage log](usage_log.md); [Evaluation](eval_report.md)

## Measured results

| Evaluation measure | Milestone 5 | Milestone 6 |
| --- | ---: | ---: |
| Overall golden-question score | 94.4% | 77.8% |
| Answerable-question score | 100% | 87.5% |
| Correct declines | 5/6 | 3/6 |
| Chat latency, median / maximum | 2.550 / 4.147 s | 2.507 / 19.218 s |
| Agent tasks passed / consistent trial pairs | — | 6/6 tasks, 3/3 pairs |
| Agent latency, median / maximum | — | 0.031 / 0.032 s locally |

Milestone 6 uses the latest answer for each question after targeted reruns. Its first full pass scored 52.8% with 1/6 correct declines. [Evaluation report](eval_report.md)

The raw baseline averages **70.9 minutes across four complete Monday–Sunday weeks**, including reconstructed entries. I have no comparable app week that includes advance planning time, so the **under-30-minute target** remains unproven. First-time Meal Ideas feedback is pending. [Baseline log](baseline_log.md); [Usage log](usage_log.md); [User test notes](user_test.md)

## Measured cost

Recorded inference averaged **$0 per chat question** on Groq Free in both milestones and **$0 per agent run** in Milestone 6. One question and zero agent runs over 16 logged days project to **about 1.9 questions per user or 188 for 100 similar users per 30 days**. Inference would be $0 within the free quota at either volume. Groq can throttle bursts because the provider shares rate limits across the account's organization. At the Milestone 5 paid comparison of $0.00270 per question, inference would cost about $0.005 and $0.51 per month, respectively. [Usage log](usage_log.md); [Milestone 5 cost model](eval_m5.md#monthly-cost-estimate); [Evaluation report](eval_report.md); [Groq limits](https://console.groq.com/docs/rate-limits)

The documented setup implies **$0 per month in fixed service fees** on Render and Supabase free tiers with TheMealDB's educational API access. Account statements and labor hours are unavailable in the project record. The brief's $40–$50 estimate covered development subscriptions. Its later 30-questions-per-month estimate assumed daily chat use. Confirm actual charges and whether the proposed release qualifies for current recipe access before expanding. Track maintenance and support hours during the pilot. [Cost estimate](implementation_brief.md#4-early-cost-estimate); [Render configuration](../render.yaml); [TheMealDB terms](https://www.themealdb.com/terms_of_use.php)

## Risks and monitoring

Visitors browse a read-only catalog. Sign-in gates chat and proposal review. The agent can create a pending draft, and a person can accept or reject it. Role tests denied self-approval and catalog deletion. Red-team tests blocked malformed requests and invalid recipe evidence. Chat declined one allergy question and initially gave a false reason for declining an export. In the latest golden-question results, three of six responses fell short of the full decline criteria. At scale, unsafe assurances could harm diners and wrong quantities could waste shoppers' time and money. Chat sends question text to Groq, and the shared password limits reviewer accountability. [Permissions](implementation_brief.md#73-a-permissions-matrix); [Red-team tests](red_team.md); [Evaluation](eval_report.md)

| Monitor | Alert threshold | Recipient |
| --- | --- | --- |
| Catalog freshness | Over eight days since successful sync | Project owner |
| Chat quality and safety | Below 90% overall, any benchmark decline below full credit, or any reported unsafe assurance | Project owner |
| Chat availability and spend | Rate limits on over 5% of a day's questions or any unexpected charge during the free pilot | Project owner |
| Proposal integrity | Any self-approval or proposal without verified recipe evidence | Project owner |

## Adoption plan

Invite household meal planners who regularly start with food on hand. Begin with Browse and Pantry. Show amounts, source recipes, and freshness so people can verify a choice. Use first-time task completion and reported blockers to prioritize usability changes. Peer observations are pending. Recipe variety is a concern from my own usage log. [Usage log](usage_log.md); [First-time test](user_test.md)

## Measured verdict

Across **29 baseline dinners**, median decision time was **11 minutes**, or **3 minutes** among the 14 timed entries. Across **7 app uses in 16 logged dinners**, the median was **1 minute**, or **1.5 minutes** after excluding the two preplanned meals and one meal-kit dinner. Confidence stayed at **5/5**. The observed times were lower, but the samples cannot establish time saved. On December 2, I used the views and chat to choose Lasagna Sandwiches. After the course, I plan to keep using the catalog for ideas and checklists. [Baseline log](baseline_log.md); [Usage log](usage_log.md)

## Final scorecard

| Factor | 4.3 | 7.3 | Final | Evidence for rating changes |
| --- | --- | --- | --- | --- |
| Real user and workflow | Green | Green | Green | — |
| Data access | Green | Green | Green | — |
| Data understanding | Yellow | Yellow | Yellow | — |
| Freshness and monitoring | Green | Green | Green | — |
| Grounding | Yellow | Yellow | Yellow | — |
| Bounding autonomy | Yellow | Green | Green | [Role denials and human review](agent_design.md#database-permission-proof) |
| Evaluation | Green | Green | Yellow | The first full Milestone 6 run and targeted reruns revealed regressions. A fresh full run is needed to verify recovery. [Evaluation report](eval_report.md) |
| Measured value and cost | Green | Yellow | Yellow | [Seven uses and no comparable app week](usage_log.md) |
| Adoption | Yellow | Yellow | Yellow | — |
| Governance and accountability | Green | Yellow | Yellow | [Shared review access and prompt-based safeguards](implementation_brief.md#73-d-implementation-scorecard-version-2) |

Measured value is the biggest change for the funding decision. Four unscheduled dinner choices (including one using chat) and low inference cost justify further testing while the weekly savings target remains open. [Prior ratings](implementation_brief.md#6-scorecard-self-assessment-version-1)

## Recommendation

**Keep piloting the catalog and checklist.** Before expanding, complete the first-time test, address any blockers it reveals, time a comparable full week including advance planning, and verify bills and capacity. Keep chat optional until a fresh full run reaches 90% overall and all six benchmark declines pass. Keep the agent experimental until repeat use shows a benefit and individual reviewer accounts are in place.
