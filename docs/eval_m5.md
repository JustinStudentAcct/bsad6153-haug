# Milestone 5 evaluation

## Run and review

The [runner](../evals/run_evals.py) calls the same `ask()` function as Streamlit.
It runs the reference SQL separately in a read-only `app_reader` transaction.
The reference is captured after each chat answer. A sync during the run can
change a live reference, especially the rolling seven-day totals in Q12.

1. Read the runner, tool definitions, and prompt.
2. Verify two rows of the [full results](../evals/results/m5.csv) by hand. For
   Q03, compare every remaining ingredient and measure with the reference result
   and check the excluded ingredients. For Q13, compare the answer and trace
   with `correct_behavior`, which explains the data gap.
3. Save a student-assigned `grade` and a one-line `grade_reason` for every row.
   The [runner instructions](../evals/README.md#milestone-5-runner) cover reruns.

Use the assignment's six grades: `correct`, `partial`, `wrong`,
`declined_correctly`, `should_have_declined`, and `declined_wrongly`.
Treat provider or database errors as operational failures in the notes and
decide the grade using what each answer actually delivered.

## Results

The December 2, 2026 evaluation recorded 18 responses and 12 SQL reference
results. The runner marked 12 responses as `answered` and six as `declined`.
There were no provider errors, SQL errors, or rate-limit retries. The two hand
checks were performed (more than 2 were actually performed) and student grading is now added in the `evals/results/m5.csv`.

Development verification covered all 12 answerable SQL references on Supabase
as `app_reader`. The five chatbot tools returned evidence consistent with those
references when called with the intended arguments. A controlled update was
rejected by the chatbot's read-only transaction. Simulated provider responses
exercised the answer and trace, rate-limit retries, and the pilot CSV.

| Measure | How to calculate | Result |
| --- | --- | --- |
| Overall accuracy | `(correct + declined_correctly + 0.5 × partial) ÷ all 18 graded questions`. | 94.4% |
| Answerable-question accuracy | `(correct + 0.5 × partial) ÷ 12 answerable questions`. | 100% |
| Decline handling | `declined_correctly` on `should_decline` questions divided by 6. | 83% |
| Average and maximum cost per question | Average and maximum of `cost_usd` for the Groq Free plan. | $0.00 average and $0.00 maximum |
| Average response time | Average of `response_seconds`, including any in-question rate-limit waits. | 2.49 seconds |

### Three instructive failures

Q18 was the only failure in the graded run.

| Question ID | What the answer got wrong | Evidence in the trace | Cause |
| --- | --- | --- | --- |
| Q18 | The answer asked for countries to compare and skipped the distinction between catalog coverage and cuisine popularity. It could have explained the distinction and offered to compare recipe counts for named countries. | `get_catalog_stats` received `{"metric": "country_counts", "with_photos": false}`. The required `countries` list was missing, so validation stopped the lookup and the trace recorded zero rows and `Invalid tool arguments.` | Model interpretation and parameter selection. The model treated a question about popularity as a catalog-wide count request. The tool compares counts for named countries. |

## Monthly cost estimate

Groq Free has a $0 inference cost under the free-plan quota. As a paid
comparison, OpenAI lists GPT-5.4 mini at **$0.75 per million input tokens**
and **$4.50 per million output tokens**, using standard uncached pricing.
[OpenAI API pricing](https://developers.openai.com/api/docs/pricing)

The full run used 43,385 input tokens and 3,550 output tokens across all
provider calls. Applied to those tokens, the paid model would cost about
**$0.00270 per question**. The monthly comparison is `$0.00270 × monthly
questions`. Count chatbot questions asked during real dinner decisions in the
[usage log](usage_log.md) and scale the observed daily rate to a 30-day month.
[Implementation Brief](implementation_brief.md)

On December 2, the one logged dinner decision with chatbot use, I asked one question. Projecting that day’s usage across 30 days gives 30 questions per month. At $0.00270 per question, the GPT-5.4 mini comparison is about $0.08 per month. Groq Free costs $0 within its quota. This projection is based on one day of use.
