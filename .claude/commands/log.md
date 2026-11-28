---
description: Add today's work session to DEVLOG.md
---
Add an entry for this work session to DEVLOG.md, directly under the first `---` line (newest first).

1. Run `git log --oneline --since=midnight` and `git status` to see what was committed today.
2. Use this conversation to fill in, under a `## YYYY-MM-DD: <short title>` heading:
   - **Built:** what changed, with commit hashes.
   - **Problems and fixes:** each error, its cause, the fix, and the lesson.
   - **How AI was used and checked:** what you (Claude) wrote, and how I verified it (tests run, numbers checked, mistakes caught).
   - **Concepts learned:** add new terms to the Concepts table at the bottom.
3. Keep it short and specific. Only include things that actually happened; ask me if unsure.
4. Show me the entry before saving, then commit it as "Update dev log".
$ARGUMENTS
