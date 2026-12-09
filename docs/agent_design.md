# Dinner proposal agent

**Task.** Given the ingredients on hand and an optional recipe category, propose one catalog dinner and a shopping checklist for the ingredients still needed.

**Trigger and review.** Sign in, open Dinner agent, choose pantry ingredients and an optional category, and click **Run agent**. A successful run saves one pending proposal with the exact TheMealDB meal ID, ingredient slots, and supporting calls. A person can add a note and accept or reject the proposal. Acceptance records the dinner decision in Meal Ideas. The grocery-cart integration from the original proposal is deferred.

**Limits.** At most five traced steps, a 15-second budget for proposal work, and $0 in inference spend per run. The run shares one deadline across catalog and proposal queries. Final trace persistence can use a separate bounded connection if the work deadline expires. The workflow reads at most one candidate and its 20 catalog slots and uses no language model.

**Should this be an agent?** The next action depends on the catalog. With a matching recipe, the workflow loads the selected meal's full ingredient evidence, checks it against the catalog, and saves a proposal. If the search is empty or the ingredient evidence is missing or changes, the workflow stops. These decisions fit a deterministic, tool-using workflow. The existing chatbot is available for conversational exploration of meal preferences, and the agent uses the same catalog logic for its structured inputs.

## Database permission proof

These checks ran on PostgreSQL 16 using the project schema and grants and a read-only copy of the Supabase recipe catalog. Each session logged in directly as the named role. The first two statements use a false predicate so an unexpected grant still leaves rows untouched.

```text
-- Connection role verified by SELECT current_user: agent_writer
BEGIN;
DELETE FROM public.recipes WHERE false;
42501 permission denied for table recipes
ROLLBACK;

-- Connection role verified by SELECT current_user: agent_writer
BEGIN;
UPDATE public.agent_proposals SET status = 'accepted' WHERE false;
42501 permission denied for table agent_proposals
ROLLBACK;

-- Connection role verified by SELECT current_user: agent_writer
BEGIN;
INSERT INTO public.agent_proposals (run_id, content, evidence, status)
VALUES (1, 'probe', '{}', 'accepted');
42501 permission denied for table agent_proposals
ROLLBACK;

-- Connection role verified by SELECT current_user: app_reader
BEGIN;
UPDATE public.agent_proposals SET content = 'probe' WHERE false;
42501 permission denied for table agent_proposals
ROLLBACK;
```

Streamlit review verified the allowed path under `app_reader`. Local proposal 6 became `accepted` with “Cook this tonight.” and local proposal 7 became `rejected` with “Choose something else.” Both received a review timestamp, and trying to review either row again returned no change.

## Hosted setup

1. In the Supabase SQL editor for the existing catalog, apply the Milestone 6 section at the bottom of [db/schema.sql](../db/schema.sql) in its own transaction. Apply [db/roles.sql](../db/roles.sql) afterward.
2. Set the `agent_writer` password in the SQL editor. Set its Supabase session-pooler connection string as `AGENT_DATABASE_URL` in local `.env` and in Render. Keep the existing `APP_DATABASE_URL` for `app_reader`. Store credentials outside Git.
3. After deploying, sign in and make two test proposals. Review them and check the rows in Supabase. Repeat the rollback checks against the hosted roles for the screencast.
