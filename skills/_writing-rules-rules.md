---
description: How rules, skills and checks in this repository are written, kept short and kept from contradicting each other.
---

# Writing rules

**writing-rules:1. Simplify by removing.** Before adding a rule, look for one to change or delete. Each rule has one home; everywhere else links to it.

**writing-rules:2. No ceremony.** A rule may ask for a better result. It may not ask for paperwork: forms, declarations, ranks, sign-offs, special commit lines, or a file that says the work was done.

**writing-rules:3. Refusals have one list.** They are in `hooks/permitted-refusals.json` and explained in the kernel. A rule that holds something back names one of them. A new one is the owner's own decision.

**writing-rules:4. Prefer a check to a reminder.** If a tool's default leads people wrong, fix the default or test for it. Say a check exists only when it does.

**writing-rules:5. Write for someone doing the work now.** Short, present tense, with the reason if it is not obvious. Incidents, dates and session names belong in Git history.

**writing-rules:6. One case is not a rule.** Wait for a third, or for the owner to ask.

`bin/coherence.py` tests this and the size of the whole. Changing the test, its phrases or its ceilings is the owner's own decision.
