# Launch copy — prepared, not posted to social accounts

A queue alert cleared. Accepted work was gone.

In opsim's synthetic queue exercise, deleting pending jobs passes the naive
health check. So do several changes that weaken authentication or retry behavior.
Those are the failures this alpha asks its recovery evaluator to reject.

I'm releasing opsim as an open-source, local-first recovery exercise: deploy the
incident, inspect it, repair it, verify the obligations, then read the debrief.
It currently contains one HTTP/SQLite scenario. No cloud account or Docker is
needed for that core workflow.

The repository includes the parts that made earlier results untrustworthy:
frozen false acceptances, a test that could recreate missing work, an
indeterminate commit/receipt-retry gap, and recorder cleanup failures. Their raw
counterexamples and revised checks remain inspectable.

The engineering evidence is internal: 37 tests, a repair matrix with three accepted
alternatives and ten rejected/no-repair controls, crash/storage-fault probes, and
a bounded persistence model. The model is not physical power-cut testing.
The project is AI-assisted; passing CI does not make its reviewer independent.

The missing evidence is outside use. I'm looking for an engineer to complete the
workflow without live coaching, or challenge the frozen evaluator with a legitimate
repair and an unsafe one. Record the expected verdict first. If the grader gets it
wrong, the counterexample belongs in the repository.

Source and release: https://github.com/EdwinJdevops/opsim
Review challenge: https://github.com/EdwinJdevops/opsim/issues/1
Operator pilot: https://github.com/EdwinJdevops/opsim/issues/4
