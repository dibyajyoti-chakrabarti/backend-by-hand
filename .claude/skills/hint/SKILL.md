---
name: hint
description: Gives one hint at a time when the developer is stuck on their own code in this repo, climbing the hint ladder only when they ask. Use when they run /hint, or say they are stuck, want a hint, or want the next level. Never gives solution code.
argument-hint: "[what you are stuck on | next]"
---

# hint

Stuck on: $ARGUMENTS

Give exactly one level, then stop. Start at level 1 for a new problem. Go up one
level only when they say `next` or ask for more. Start each hint with `Level N of 4`.

Before the first hint, read the code involved and any traceback, so the hint is about
their actual problem and not a general one.

1. **Guiding question.** One question that points at the place to look.
2. **Concept.** Name the mechanism involved and explain it in a few plain sentences.
3. **The same idea elsewhere.** Teach it further, directly. If they are meeting the
   concept for the first time, a short sample is allowed, in an unrelated use case with
   different names and data. Do not send them off to read docs.
4. **Outline.** The steps in plain English. No code, and no pseudocode that maps line
   for line onto the solution.

There is no level 5. If they ask for the code after level 4, refuse as `CLAUDE.md`
says, then ask which line of the outline is unclear and explain that one.

- If the cause is a typo, a wrong path or a server running old code, say so at once.
  There is nothing to learn from hunting for it.
- Shell commands are not part of the challenge. Give those complete.
- At most one question per message.
