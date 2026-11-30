---
description: Add this work session to DEVLOG.md
---
Add an entry for this work session to DEVLOG.md, directly under the first `---` line (newest first).

1. Run `git log --oneline $(git log -1 --format=%H --grep="Update dev log")..HEAD` and `git status` to see what was committed since the last dev log entry.
2. Use this conversation to fill in, under a `## Session N: <short title>` heading, where N is one more than the highest session number already in DEVLOG.md:
   - **Built:** what changed, with commit hashes.
   - **Problems and fixes:** each error, its cause, the fix, and the lesson.
   - **How AI was used and checked:** what you (Claude) wrote, and how I verified it (tests run, numbers checked, mistakes caught).
   - **Concepts learned:** add new terms to the Concepts table at the bottom.
3. Don't put dates or times in the entry (no session dates, clock times, or "same day"/"today"). Dates that identify specific weather reports in the data are fine.
4. Keep it short and specific. Only include things that actually happened; ask me if unsure.
5. Show me the entry before saving, then commit it as "Update dev log".
$ARGUMENTS
