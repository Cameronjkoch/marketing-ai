# Learnings

What Cameron approves and rejects, and what that means for the next drafts. REVIEW keeps this short.

## Feedback so far (as of 2026-12-11 07:41)
- 0 approvals, 0 rejections. 25 outreach emails went out on auto send (2026-12-10), so they never needed an OK. 4 social drafts (16, 17, 43, 44) still wait. No taste signal yet, so keep variety in social topics until he weighs in.
- Funnel after the first 25 emails: 0 free checks. Too early to judge. If still 0 after several days of sends, change the email angle (opening line, type of observation), not the volume.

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
- The local clone's master often doesn't match origin (shallow or unrelated history). Check with the GitHub compare API or unshallow, then reset to origin/master before working.
