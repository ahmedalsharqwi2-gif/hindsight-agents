# Runbook — the live session once the Meko key exists

Everything below is one pass, in this order. Each step says what it must produce before the next one
starts; if a step's output does not appear, stop there instead of continuing.

## 0. The key

The vault must hold a login named `Meko API key (Jan 2027)` with a password. Copy it to a file only:

```
tools vault write-file --key password --name 'Meko API key (Jan 2027)' --return-channel app_chat
```

Then, in the workspace box, check it before anything else (one request, no writes):

```
cd /workspace/hs
KEY=$(cat <the path write-file returned>)
curl -sS -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $KEY" -H 'User-Agent: hindsight-agents/0.1' \
  'https://api.mekodata.ai/api/v1/datapacks?limit=1'
```

`200` means go. `401` means the key is wrong or expired: stop, report, do not retry in a loop.

## 1. Rebuild the datapack

```
MEKO_API_KEY=$KEY python3 -m tools.rebuild_datapack
```

Must produce, in this order: two datapack ids, `documents: 37/37` (36 documents plus the rule card as a
knowledge document), a card artifact hash with `identical=True`, at least three promoted lessons, ten
held-out rows, and two separation lines that each list only their own datapack's documents. It writes
`runs/rebuild-state.json` as it goes and skips finished steps on a rerun, so a quota stop costs nothing.

Finish with `docs/results/rebuild.json` present and its `built` date filled.

## 2. The artifact checks

```
MEKO_API_KEY=$KEY MEKO_DATAPACK_ID=<main id from rebuild.json> python3 -m tools.meko_artifact
```

Must show `identical=True` and the second datapack returning `found=False status=404`. Add `--cases 5`
only if the model quota allows; it is not required for the claim.

## 3. The resume

```
MEKO_API_KEY=$KEY python3 -m tools.resume_demo
```

Must show the run stopped on purpose after step 0, a checkpoint memory id, a resumed run with
`restored=1`, `re-run=2`, and a verification line with 0 problems and a valid chain.

## 4. The Meko portal screenshot for the video

Open the datapack page in the cloud browser, signed in as the account that owns the rebuilt datapack, and
capture one screenshot that shows the datapack with the artifact and the memories/lessons in it. Release
the lease in the same turn it is taken.

## 5. The final video

Save the portal screenshot as `/downloads/meko-datapack.png`, then make one edit on project
`video-01MB9258CNGP9DVDNXF5244YA6` with `demo/scenes-v4.json`, which already has that picture scene in
place (scene 9, `picture_fit: fill`, no title and no line) and the narration for it. Keep it at 120 s.
If the file is missing, the edit stops at that scene and says so; nothing is rendered with a broken path.

## 6. Documentation

* README: replace "pending" with the recorded results and the `built` date from `rebuild.json`.
* `docs/RESULTS.md`: add the rebuilt datapack's ten decisions as their own row, labelled as a rebuild,
  and leave the December numbers untouched.
* `docs/submission.md`: fill the `[PENDING]` lines, then it goes to Ahmed for approval before anything is
  submitted on HackerEarth.
* Deck `docs/slides/Hindsight-Agents-deck.pptx`: slide 14 ("Done, and next") and the results slides get the
  rebuilt datapack's numbers and the two new primitives, then the PDF is re-exported.

## 6b. Before the entry is touched on HackerEarth

Sign in to HackerEarth as a7med851 and confirm the entry is still editable and which fields it holds
(video URL, presentation, demo link, repository URL, documentation). The submission deadline on the
challenge page is 17 January 2027, 9:30 AM Pacific, which is 19:30 Cairo, not 23:59. Nothing is saved or
published there without Ahmed's approval of the final text.

## 7. What still needs Ahmed

* Approval of the final submission text before it is published.
* Nothing else: no payment, no card, no new account.
