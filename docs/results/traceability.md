| Condition | Decisions | Cited rules all traceable | Median steps | Median characters to explain one decision |
|---|---|---|---|---|
| `full-context` | 30 | 30/30 | 3 | 1,396 |
| `meko+lessons` | 30 | 30/30 | 3 | 1,386 |
| `meko+lessons-v2` | 31 | 30/31 | 3 | 2,611 |
| `meko+pinned` | 30 | 30/30 | 3 | 1,452 |
| `meko+pinned+lessons` | 30 | 30/30 | 3 | 1,413 |
| `meko+pinned+lessons-v2` | 30 | 30/30 | 3 | 2,645 |
| `meko-card-fetch` | 30 | 30/30 | 3 | 1,433 |
| `meko-retrieval` | 30 | 30/30 | 3 | 1,397 |
| `pinned-only` | 30 | 30/30 | 3 | 1,380 |
| `train` | 24 | 23/24 | 3 | 1,332 |

295 decisions in this trace; 293 of them cite only rules that were retrieved for that decision. The 2 that do not are the two runs `blackbox check` already names (POL-01 cited, never retrieved), kept in the table rather than hidden.

Read `full-context` separately: it puts the whole handbook in the prompt, so every citation is traceable by construction and the row says nothing about retrieval. The rows that mean something are the ones that retrieve: there a citation is traceable only if the retrieval actually returned that rule.
