# Milestone 6 evaluation

The chatbot evaluation used the live Supabase catalog through `app_reader` and the project's Groq model. The agent ran against PostgreSQL 16 with the project grants and a read-only copy of 790 recipes from Supabase. The six agent trials checked proposals against an independently ranked catalog query. [Agent tasks](../evals/agent_tasks.csv) · [Agent results](../evals/results/m6.csv)

| Measure | Milestone 5 | Milestone 6 |
| --- | ---: | ---: |
| Golden-question accuracy, including correct declines | 94.4% | 77.8% |
| Answerable-question accuracy | 100% | 87.5% |
| Should-decline handling | 5/6 (83.3%) | 3/6 (50.0%) |
| Agent task success | No agent | 6/6 |
| Agent consistency across both trials | No agent | 3/3 pairs, same outcome and meal ID where applicable |
| Average inference cost per golden question | $0.00 | $0.00 |
| Average inference cost per agent run | No agent | $0.00 |
| Golden response time, median / maximum | 2.550 s / 4.147 s | 2.507 s / 19.218 s |
| Agent response time, median / maximum | No agent | 0.031 s / 0.032 s locally |

Each correct answer or correct decline earns one point. A partial earns half a point. The Milestone 6 column takes the last measured answer for each ID after targeted reruns. The first complete 18-question pass scored **52.8%**, with **1/6** correct declines, a **11.919 s** median, and a **29.003 s** maximum. Targeted reruns measured fixes and recovery under longer request spacing. The samples reflect different provider load and are single trials per question for scoring. [Milestone 5](../evals/results/m5.csv) · [First full pass](../evals/results/m6_golden.csv) · [Targeted rerun](../evals/results/m6_golden_followup.csv) · [Pantry follow-up](../evals/results/m6_pantry_followup.csv)

## Failures and changes

| Primary cause | First full pass | Latest measured answers |
| --- | --- | --- |
| Model misreading a correct result or omitting requested fields | Q02, Q04, Q05, Q10, Q11 | Q02 reversed the pantry order, Q03 combined separate oil slots, and Q04 omitted counts. |
| Missing data handled with an incomplete explanation or follow-up | Q13, Q14, Q15, Q17 | Q13 still omitted the request for household constraints. Q15 omitted storage dates and the follow-up. Q17 omitted the data-gap explanation and shopping-list offer. |
| Bad parameters | Q18 called the country-count tool without countries. | Q18 declined correctly without a tool call. |
| Provider rate limit | Q01 and Q03 completed lookups but never composed answers. | Both returned answers when rerun. |

Model interpretation and answer assembly were the most frequent failures. Commit `ca473cd` asks the chatbot to preserve requested fields, gives instructions for common data gaps, and handles the explicit catalog-count versus cuisine-popularity question in code. Q05, Q10, and Q11 improved from partial to correct. Q04 changed from counts alone to ingredient names alone and remains partial. Q14 and Q18 now meet the full decline criteria. The Q18 prompt-only attempt in `a98423e` still made two invalid country-count calls. The code path returned the coverage explanation and a bounded alternative with zero calls. [Q18 before](../evals/results/m6_q18_before.csv) · [Prompt-only attempt](../evals/results/m6_q18_after.csv) · [Code result](../evals/results/m6_golden_followup.csv)

Q02 initially found the correct matches but omitted the exact-name rule. One retest misread both valid rows as near matches. Commit `18a272c` annotates the pantry result for the model with the meaning of an exact match and the additional-ingredient count. The next Q02 used both correct recipes and counts, but reversed their order. Q09 remained correct. The agent ranking comes directly from the catalog query and the six evaluations checked its output against independent SQL. [Pantry follow-up](../evals/results/m6_pantry_followup.csv) · [Agent trials](../evals/results/m6.csv)

Golden accuracy and decline handling both fell from Milestone 5. The later model answers omitted requested details even when correct tool rows were available, and some declines omitted the catalog gap or a useful next step. The timing maximum also rose. The retained Q06 answer took 19.218 s with three rate-limit waits. The retry path was already present in `c981ccc`. The trace attributes the delay to provider throttling and gives no evidence of a slower SQL query introduced in Milestone 6.

Commit `a98423e` introduced the dinner agent, exact-ID ingredient lookup, and human review. Both successful tasks returned the same meal and shopping slots twice. Both no-match trials declined. All six stayed within five steps and used zero model calls, which also explains the $0 agent inference cost. The local agent timings measure run and database work on the host, and hosted timings remain to be measured. [Annotated agent trace](agent_traces.md)
