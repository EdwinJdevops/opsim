# v0.3 candidate

- Reproduced a historical-replay blind spot against frozen v0.2 without modifying its evaluator.
- Retained both maintenance counterexamples and a safe control across three repetitions each.
- Added checks for all previously witnessed request IDs before and after restart.
- Preserved a failed first candidate whose probes accidentally recreated deleted work; recorded completion before active probes and skipped retries for missing/invalid completions.
- Passed the 15-test suite, three 13-case native matrices, and a 13-case Chaos Toolkit matrix using the same evaluator.
- Kept external review pending; prepared an unsent technical addendum. No further outreach was sent.
