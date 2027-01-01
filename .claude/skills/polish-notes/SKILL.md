---
name: polish-notes
description: Rewrites the raw dated notes of a finished component in this repo into one neat, readable markdown page, organised by topic and built only from what the raw notes say. Overwrites the notes file. Use when the developer runs /polish-notes, or asks to clean up, organise, tidy or rewrite the notes of a component that is done. Not for adding a new note, and not for a component still in progress.
argument-hint: "[component number, such as 02]"
---

# polish-notes

Component: $ARGUMENTS

While a component is being built, its notes are a log: dated lines, repeats, questions
answered three days later. That is right for capturing and poor for reading. This skill
turns the log into a page the developer can reread in a few months and follow.

The file is `notes/NN-name.md`, or `00-raw-http-server/NOTES.md` for component 0.

## Before writing

1. **Is it finished?** The README table must show the component as done. If not, say so
   and stop, because rewriting a live log loses the thread of the work.
2. **Is the raw version safe?** Run `git status --short -- <file>` and
   `git log -1 --format=%h -- <file>`. This overwrites the only readable copy, so if the
   file is untracked or has uncommitted changes, ask the developer to commit it first
   and stop. Keep the commit hash for the footer.
3. **Read the whole file**, then the code it talks about. The code is how you tell which
   open questions have since been closed.

## What goes in

The raw notes are the only source. Do not add theory, tips or topics they never
mention, even useful ones: these are the developer's notes, not a tutorial.

- **Group by topic, not by date.** Order the topics so each one builds on the last.
- **Merge repeats.** The log often records one event two or three times. Write it once,
  keeping every detail that appears in only one of the versions.
- **The latest entry wins.** When something was replaced, describe where it ended up.
  Keep the earlier version only where the change taught something.
- **Keep what makes the notes theirs:** wrong predictions and what corrected them, bugs
  and how they were caught, their own analogies, and the actual test results with real
  values. These are worth more than the definitions.
- **Settle the open items.** Check each one against later notes and the code. Closed
  ones move into their topic as facts. Only what is truly open goes under Still open.
  If you cannot tell, leave it open.
- **Fix typos and grammar quietly.** If a technical claim looks wrong or two notes
  disagree, check it by running something or reading the source. Write the correct
  version and tell the developer in your reply. Never change a claim silently.
- **Code:** keep short snippets and commands that are in the raw notes. Where a long
  snippet also lives in the repo, name the file instead. Never add solution code.
- Never copy a password, key or token into the page.

## Shape

```
# Component N: Name

<one or two sentences: what was built, and where the code is>

## The short version
<5 to 8 bullets: what to remember if nothing else is read>

## 1. <Topic>
...

## Gotchas
<small traps that do not belong to one topic>

## Decisions
<what was chosen, and why>

## Still open
<each with what would settle it, or the component where it matters>

---
<small footer: when it was polished, and the command that shows the raw log>
```

Drop any section the notes have nothing for. Use a table when comparing things or
listing test results, a code block for commands and raw output, and short paragraphs or
bullets for the rest. Write plainly, in the first person where the notes do. No em
dashes or en dashes.

## Check before finishing

Run this from the repo root after writing:

```
python3 .claude/skills/polish-notes/scripts/missing_terms.py <file> <commit>
```

It lists the identifiers, numbers and commands that are in the raw version and not in
the new one. It is a list of things to look at, not a score. For each, either it was
dropped on purpose (a repeat, an old path, a detail that was replaced) or a fact was
lost and needs to go back in.

Then reply with a few lines: what was corrected, which open items turned out to be
closed, and anything left out on purpose. Do not commit unless asked.

## Running it again

If dated lines were added under a page that is already polished, fold them into their
topics in the same way and update the footer. Keep the original raw log command and add
the new one.
