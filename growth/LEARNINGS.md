# Learnings

What Cameron approves and rejects, and what that means for the next drafts. REVIEW keeps this short.

## Feedback so far (as of 2026-12-12 07:41)
- Still 0 approvals and 0 rejections. Outreach goes out on auto send, so only social, blog, newsletter and listing drafts wait. 11 pending (16, 17, 43, 44, 53, 54, 63, 73, 74, 75, 76). No taste signal yet, so keep variety in social topics.
- Pending is close to the 15 limit. Once past 15, SOCIAL and CONTENT make fewer drafts until Cameron catches up.
- Funnel after 50 emails over two days (12-10 and 12-11): 0 free checks, signups flat at 4 (includes test accounts). If still 0 after the 12-12 sends, change the email angle (opening line, type of observation), not the volume.

## Outreach
- The daily cap is 25 and is shared by all OUTREACH runs. Check `outreach_sent_today` first. When the cap is hit, do a BUILD instead of writing emails that can't send.
- One OUTREACH batch per hour slot. If the slot already ran, skip.
- Spread wins. The first 25 covered 24 states and about 25 different trades, with 0 skipped as already contacted.
- Good observations were concrete and checkable on the homepage (city missing from the title, no FAQ page, leftover template text, two different sets of hours, broken About link).

## API and token
- When /api/growth/status returns 404 with a set token, the Render value is the problem. Log it once per run, don't retry in a loop, and still do work that doesn't need the API.
- Funnel `signups_total` counts every user row, test accounts included. Don't present it as real customers.

## BUILD
- Small free check fixes with a failing test first have worked every time. Every deploy came back healthy, sometimes after a brief 502 during the swap.
- The local clone's master often doesn't match origin (shallow or unrelated history). Check with the GitHub compare API or unshallow, then reset to origin/master before working. On 12-12 it matched after a plain pull.
- BUILD-safe backlog items ran out on 12-12. BUILD has been finding its own fixes, now also on the fact check (verify.py) and the growth API, not only the free check.
