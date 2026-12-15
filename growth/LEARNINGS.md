# Learnings

What Cameron approves and rejects, and what that means for the next drafts. REVIEW keeps this short.

## Feedback so far (as of 2026-12-15 07:41)
- 0 approvals and 0 rejections after five days. Outreach goes out on auto send, so only social, blog, newsletter and listing drafts wait. 19 pending (16, 17, 43, 44, 53, 54, 63, 73-76, 102-105, 132-134, 171). No taste signal yet, so keep variety, and avoid topics already pending (page titles and FAQs are each covered twice).
- Pending is OVER the 15 limit. SOCIAL and CONTENT make one draft at most until Cameron catches up, and say so in REPORT.md.
- Funnel after 125 emails over five days (12-10 to 12-14): 0 free checks, signups flat at 4 (includes test accounts). The free check page loads fine (0.5s on 12-15).
- The shorter, observation-first angle started 12-13 (50 sent by 12-14). REVIEW on 12-16 judges it at 75. If still 0, suspect deliverability before wording and say so. Cameron was asked three times to check inbox placement.
- Can't see opens, replies, bounces or spam placement from the status API.
- A send that fails goes back to `approved` with no sent_at and is never retried (dashboard.send_due_now). id 122 has sat that way since 12-13 10:49. REVIEW flags such ids to Cameron. The reason is only on his dashboard.
- Runs can vanish. 12-14 18:41 to 12-15 01:41 (all but 21:41 LISTINGS) left no commit, LOG line or draft. REVIEW checks `git log` for gaps and tells Cameron. A missed QA or SOCIAL should run at its next slot as normal, not double up.

## Outreach
- The daily cap is 25 and is shared by all OUTREACH runs. Check `outreach_sent_today` first. When the cap is hit, do a BUILD instead of writing emails that can't send.
- One OUTREACH batch per hour slot. If the slot already ran, skip.
- Spread wins. The first 25 covered 24 states and about 25 different trades, with 0 skipped as already contacted.
- Quiet day pattern: the 25 cap is used by about noon (4 batches), afternoon OUTREACH slots do BUILD.
- Good observations were concrete and checkable on the homepage (city missing from the title, no FAQ page, leftover template text, two different sets of hours, broken About link).

## API and token
- When /api/growth/status returns 404 with a set token, the Render value is the problem. Log it once per run, don't retry in a loop, and still do work that doesn't need the API.
- Funnel `signups_total` counts every user row, test accounts included. Don't present it as real customers.

## BUILD
- Small free check fixes with a failing test first have worked every time. Every deploy came back healthy, sometimes after a brief 502 during the swap.
- The local clone's master often doesn't match origin (shallow or unrelated history). Check with the GitHub compare API or unshallow, then reset to origin/master before working. On 12-13 it was stale again (unrelated history). `git fetch --deepen=200 origin master` then `git merge --ff-only origin/master` fixed it.
- LISTINGS: There's An AI For That has no free listing ($49 minimum). Prefer free directories first.
- BUILD-safe backlog items ran out on 12-12. BUILD has been finding its own fixes, now also on the fact check (verify.py) and the growth API, not only the free check.
