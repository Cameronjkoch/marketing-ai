# Learnings

What Cameron approves and rejects, and what that means for the next drafts. REVIEW keeps this short.

## Feedback so far (as of 2026-12-13 07:41)
- Still 0 approvals and 0 rejections after three days. Outreach goes out on auto send, so only social, blog, newsletter and listing drafts wait. 15 pending (16, 17, 43, 44, 53, 54, 63, 73-76, 102-105). No taste signal yet, so keep variety in social topics.
- Pending is AT the 15 limit. SOCIAL and CONTENT should make fewer drafts (one at most) until Cameron catches up. Past 15, say so in REPORT.md.
- Funnel after 75 emails over three days (12-10 to 12-12): 0 free checks, signups flat at 4 (includes test accounts). The free check page loads fine, so the link isn't the cause.
- Angle change starts 12-13: shorter emails (about 70 words), open with the observation not the intro, tie it to what happens when a customer asks ChatGPT about their kind of business, say in one line what the free check gives (whether AI names them for real customer questions, and who it names instead). Note the result sits behind an email box (templates/free_check.html), so say they get it after leaving an email. Compare free checks after 12-13 against the 75 before.
- Can't see opens, replies or spam placement. Cameron was asked to check inbox placement. If he reports spam, fix deliverability before wording.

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
