---
name: finish-component
description: Closes out a finished component in this repo by checking the agenda, notes, README status and git tag.
argument-hint: "[component number]"
disable-model-invocation: true
---

# finish-component

Component: $ARGUMENTS

With no number given, use the one in progress in the README table.

1. **Agenda.** Compare each step in the README agenda with the code and `notes/`. If a
   step has no sign of being done, name it, ask about it, and stop there.
2. **Leftovers.** Collect the open points from the component's notes. Say which ones the
   next component depends on. They do not block finishing.
3. **Secrets.** Look for passwords, keys and tokens in the files the component touched.
   This repo is public, so report file and line, without printing the value.
4. **Notes.** Add one dated line saying the component is done and what carries over.
5. **README.** Mark the component and its agenda steps as done.
6. **Git.** Show the exact commands to commit, tag (`cN-name`, such as `c3-auth`) and
   push the tag. Ask once whether to run them. Run nothing until the developer says yes.
7. **Polish.** Once the raw notes are committed, say that `/polish-notes` can now turn
   them into a readable page.

Reply with a few lines: what was checked, what carries over, and the git question. Do
not start the next component or preview its steps.
