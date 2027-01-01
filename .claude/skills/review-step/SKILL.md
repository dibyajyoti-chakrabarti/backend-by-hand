---
name: review-step
description: Reviews code the developer wrote by hand in this repo, as a senior who says where and why but never writes the fix. Use when they run /review-step, or ask for a review or check of their own code here, such as "is this right" or "review my route". Prefer this over a general code review in this repo, because those propose fixes.
argument-hint: "[file, function or route]"
---

# review-step

Review: $ARGUMENTS

With nothing given, review the code for the step in progress: see the README agenda and
the newest lines in `notes/`. Ask only if that leaves it unclear.

## How

1. Read the whole file and whatever it calls, not just the function named.
2. Look for real problems, in this order: wrong behaviour, security, data loss or leaked
   connections, wrong status codes, then clarity.
3. Confirm each one against the code. If you are not sure, give a curl command that
   would show it, and say what result to look for.
4. Check `notes/` first. Something already listed there as open or carried over is
   known, so mention it only if this step makes it worse.

## Reply

Start with the verdict in one line: good to move on, or not yet.

Then at most three findings, worst first, each in this shape:

`file:line`: what goes wrong, with the input that triggers it. Why it happens. The
concept to think about.

- Never write the corrected code, in full or in part. Do not describe it so exactly
  that it only needs typing out.
- If there are more than three, say how many are left and stop there.
- Leave out style nits unless asked.
- If the code is fine, say so and stop. Do not invent findings.
- If something is worth keeping, add a short dated line to the component's file in
  `notes/`, following the notes rules in `CLAUDE.md`.
