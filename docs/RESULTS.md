# Measured results

Same 30 held-out cases per variant (`train` is the 24-case training pass). Real Gemini `usageMetadata` token counts, planner call included.

| Variant | Cases | Correct | Accuracy | Mean tokens / decision |
|---|---|---|---|---|
| full-context | 30 | 29 | 96.7% | 24100 |
| meko-retrieval | 30 | 12 | 40.0% | 1787 |
| train | 24 | 14 | 58.3% | 1643 |
| meko+lessons | 30 | 16 | 53.3% | 1717 |
| meko+pinned | 30 | 28 | 93.3% | 3213 |
| meko+pinned+lessons | 30 | 29 | 96.7% | 3258 |
| meko+lessons-v2 | 30 | 11 | 36.7% | 1941 |
| meko+pinned+lessons-v2 | 30 | 28 | 93.3% | 3397 |
