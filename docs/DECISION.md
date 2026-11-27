# Decision after the historical-replay audit

Date: 2026-11-25. Status: internally tested candidate; outside review pending.

Frozen v0.2 passed its original checks while ordinary retries of pre-incident
requests could create duplicate effects or be rejected incorrectly after faulty
receipt maintenance. One failure family was reproduced with two SQL maintenance
counterexamples, each repeated three times; a safe control passed three times.
The frozen evaluator hash was unchanged throughout the audit.

The v0.3 candidate tests the lifetime of each witnessed request ID across the
incident and process restart, rather than only replay behavior for newly created
requests in each phase. The first candidate accidentally restored deleted work through its own retry
probes. That failed candidate is retained. The revised checks observe prior
completion first and skip retries for missing/invalid work.

The implementation still has finite coverage and the
same single-host, synthetic-workload limitations.

Continue with compact, portable incident/evaluator packages. Do not infer a
separate orchestration-platform business from these internal results. Existing
Chaos Toolkit integration remains the framework route. A real external valid
repair, external unsafe repair challenge, and voluntary repeat team use are
still required. No independent participants, outside endorsements or new
customer demand are claimed.

The November 25 review email contains the unchanged v0.2 package. This candidate
is a separate artifact. A technical addendum is prepared but has not been sent.
The defect does not invalidate the earlier statement that the original finite
11-case matrix passed; it invalidates a broader interpretation of that matrix
as evidence that historical replay behavior was covered.
