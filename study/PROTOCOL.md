# Two-minute test: protocol

Read this once before the first participant. Do not improvise; the point is that someone else
could repeat it.

## Who
People who are not software engineers and have not seen this project. Eight is the minimum we
will report; twelve is the target. Record for each person only: an ID, their role in one or two
words ("accountant", "teacher", "sales"), and which arm they were assigned. No names, no
contact details, nothing that identifies them.

## What each participant gets
One page, on your screen, opened for them. Nothing else: no repo, no README, no explanation from
you. Half get the receipt page, half get the raw trace, assigned at random by the prepare step.

## What you say, word for word
> "This is a record of a decision an AI system made. Please tell me: what did it decide, why did
> it decide that, and was it right? Take as long as you need, but I will stop you at five
> minutes. I cannot answer questions about it."

Then say nothing else. If they ask a question, repeat: "I can't answer questions about it."

## Timing
Start the stopwatch when the page appears on screen. Stop it when they finish their answer or
when you stop them at 300 seconds. Record whole seconds. If they give up, record 300 and
`correct=no`.

## Scoring correctness
You score, not them, using the audit sheet: the correct answer is the `audit says` value. Their
answer is correct if they name that decision (or its plain meaning, e.g. "the department head
has to approve") and give a reason that matches a rule the system cited. Close is not correct.
Record what they said, in their words, in the notes column.

## What we report
Median seconds per arm, the count correct per arm, and every failure with its note. If the
receipt arm is not clearly faster, we say so in the submission.
