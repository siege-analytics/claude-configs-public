---
name: update-docs
description: Keep documents true after a change, and remove duplicates. Covers docstrings, READMEs, docs folders and wikis.
allowed-tools: Read Grep Glob Edit Write Bash
---

# Documentation

After a change, search for what it made untrue: the old name, option, path, default or number. Fix every hit in the same change.

- **One home for each fact.** Everywhere else links to it. Put it as close to the code as its readers will look: docstring for how to call it, README for how to start, the docs folder for how it works, the wiki for what several projects share.
- **Duplicates:** keep the one that is right and best placed, move anything missing into it, replace the others with a link, and check the links.
- **Delete** what nobody needs. Git keeps it.
- **Write** for someone new: what it is, how to use it, what goes wrong. Show a command that works; run it first.
- **Do not document** plans as if they existed, or history that no longer matters.
- **Names shared with other projects** (tables, columns, settings): update their description where the other project reads it, and say so if you cannot.
