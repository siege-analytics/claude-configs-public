---
name: think
description: Understand a change or a problem and choose the simplest way to do it. Use for features, fixes, refactors, investigations and architecture decisions.
allowed-tools: Read Grep Glob
---

# Think first

Short for a clear change, longer for an unclear or costly one. Nothing here has to be written down or approved before work starts.

1. **What is wanted?** Say what will be different for the person who asked. Search old tickets and the project's documents; the answer may be there.
2. **What is true now?** Read the code, the data and the tests involved. Check the facts your approach rests on ([`evidence`](../_evidence-rules.md)). For a fault, reproduce it, follow it to where it starts, and look for the same fault nearby.
3. **What is the simplest thing that works?** Prefer deleting, then reusing, then the standard library, then new code. Compare options only where there is a real choice.
4. **What could go wrong that cannot be undone?** Data, money, access, a public interface. For those, plan the way back and how you will notice. For the rest, go on.
5. **Do it,** in the order that teaches you most soonest. Change course when the facts say so.

If you changed your mind about something others rely on, say so where they will see it.

If the owner asks for a plan, give the goal, the approach, the real choices with your recommendation, and how you will know it worked. One page.
