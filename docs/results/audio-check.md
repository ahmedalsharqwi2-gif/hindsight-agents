# Audio check on the demo video: machine transcript, no human listen

This is a machine check. The audio track was extracted from `demo/hindsight-demo.mp4` with ffmpeg
(16 kHz mono), transcribed by the assistant's audio tool, and diffed by hand against
`demo/voiceover-script.json`. **No person has listened to the recording.** Nothing in the entry may
say or imply that a human reviewed the audio; this file is the only claim about it.

Original video: 2:07.6, one audio track, seven spoken segments (`title`, `system`, `dash`, `report_top`,
`report_mid`, `results`, `honest`). Segment durations sum to 127.15 s.

## Transcript of the shipped video, as transcribed

> Agents make decisions nobody can explain, repeat each other's mistakes, and burn tokens re-reading everything. Hindsight Agents is a small, honest experiment on all three, built on Miko. Three agents review a purchase request. Intake reads it. Policy finds the rules. Approver decides. The policy handbook, 36 synthetic documents, lives in a Miko data pack. Every step is recorded, and a rule engine we wrote ourselves gives the right answer for each case. Here is the data pack in Miko. 36 documents in the knowledge base, which the full handbook baseline resends twice on every decision, about 23,500 tokens of context and 16 memories, all promoted. These are the lessons the agents wrote for each other. Some runs are also mirrored into Miko conversations with per-step messages and token usage. The full record is the local trace. This is the black box. For every decision, you can see what each agent looked up, which rules it applied, what it decided, and what it cost in tokens. Misses are shown first. A non-technical reader can follow it. And you can replay. In this case, the agent read a generic emergency lesson written by another agent and answered manager. The replay without the lessons gives department head, which is correct. So a lesson made the answer worse, and the black box found it. We did not hide that. Now the tokens. Giving the agents the whole handbook scored 29 out of 30 at about 24,000 tokens per decision. Miko retrieval alone was cheap, but only 12 out of 30. Adding a small pinned rule card, distilled once from the documents, got 28 out of 30 at about 3,200 tokens. About seven times fewer tokens for one case fewer. 30 cases and one seed, so treat it as a signal, not a proof. Lessons did not improve accuracy once we fixed a retrieval bug that had hidden them. We found that bug by reading our own trace. The project was built with AI help. The data is synthetic. Everything ran on free tools, and

## What the diff shows

1. **No spoken line is missing from the script.** Every phrase in the transcript maps to a sentence in
   `demo/voiceover-script.json`. The only mismatches are transcription artefacts: "Miko" for "Meko",
   "data pack" for "datapack", "36" for "thirty-six", "23,500" for "twenty-three thousand five hundred".
2. **The last sentence of the script is not in the video.** The audio stops at "Everything ran on free
   tools, and". The script's closing words, "every number is measured. The voiceover is a synthetic
   voice. Thanks for watching.", are not spoken in `demo/hindsight-demo.mp4`.
3. **The recorded `honest` segment itself is short.** `audio/honest.wav` (16.3 s) says "every number is
   measured. Thanks for watching." but omits the script's line "The voiceover is a synthetic voice."
   So the synthetic-voice disclosure is written in the script and in the README, and is not spoken.
4. **Numbers.** "23,500" is spoken as intended; "148.5" or "148,500" does not appear anywhere in the
   transcript.

## Fixed, and re-checked by machine

1. The `honest` segment was re-recorded from the script text (edge-tts, en-US-AndrewNeural, rate -3%), 19.15 s
   instead of 16.30 s. A transcript of that segment alone now ends: "... every number is measured. The voiceover is
   a synthetic voice. Thanks for watching."
2. The video was rebuilt with an audio-first assembly: the spoken track is built and measured first (133.508 s), the
   silent slide track is built to match (133.440 s) and the last frame is held for the difference, then the two are
   muxed with no `-shortest` clip (final 133.520 s, 2:14). The old build let the video length decide and lost the
   final four seconds.
3. The shipped `demo/hindsight-demo.mp4` was re-transcribed end to end. The closing words are present: "... every
   number is measured. The voiceover is a synthetic voice. Thanks for watching." The earlier transcript artefacts
   ("Miko" for "Meko", "data pack" for "datapack") are unchanged, and "148.5" still appears nowhere.

## What is still true

**No person has listened to this recording.** Everything above is a machine transcript of the audio track. The
entry must not claim or imply that a human reviewed the audio. The one check a person would add that this cannot:
whether the voice is intelligible and the pacing works for a listener.
