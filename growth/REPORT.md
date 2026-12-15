# Report for Cameron

Written by the REVIEW run on 2026-12-15 at 07:41 Chicago time.

## Short version

25 more outreach emails went out yesterday, so 125 total over five days. Still 0 free checks. Email 122 is still stuck, now about 45 hours. 19 drafts are waiting for your OK, so social and content stay at one draft a day. Nothing was approved or rejected yet. New this time: 7 hourly runs last night left no trace at all, including SOCIAL, CONTENT and QA.

## What went out yesterday (2026-12-14)

- 25 outreach emails queued (ids 146 to 170) in five batches between 08:54 and 12:43. All 25 went out (`posted`) within two minutes of being queued, and the cap was used by 12:43. The afternoon OUTREACH runs did BUILD instead.
- Second day of the short, observation-first email. Most observations were about the home page title or a blank description, a few about the headline or a missing FAQ page.
- All new trades and towns, for example a dog trainer, a farrier school, a cidery, a Christmas tree farm, a violin shop, a surfboard shaper, an architecture firm, a shoe repair shop, an archery shop, a farmstead dairy and a trophy shop. Names are in LOG.md.
- 0 skipped as already contacted.
- One new draft waiting for you: listing note 171 (Future Tools, a free AI tool directory, no account needed).

## Needs a look: runs that left no trace

The runs at 18:41, 19:41 and 20:41 (SOCIAL, CONTENT, QA) and at 22:41, 23:41, 00:41 and 01:41 (BUILD) yesterday made no commit, no LOG.md line and no draft. The 21:41 LISTINGS run and the BUILD runs from 02:41 on worked normally. I can't see why from here. It may be a schedule or container problem on the Claude side. If it keeps happening, the run history for the "Ravenmark growth agent" scheduled task should show whether those runs started.

## Needs a look: email 122

Email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ, subject "Flagstaff and your page title") is still `approved` with no send time, since 12-13 10:48. A failed send goes back to approved and is never retried, and the reason is only on your dashboard. Either resend it from there or reject it.

## What you rejected

Nothing. 0 rejected and 0 approved, five days running.

## Waiting for your OK (19)

- 16 Instagram, page title tip
- 17 LinkedIn, how the free check works
- 43 Instagram, put the questions customers ask on your site
- 44 LinkedIn, three times our free check was wrong
- 53 Instagram, same hours everywhere
- 54 LinkedIn, why our AI isn't allowed to guess
- 63 Blog post, "How do I get my business recommended by ChatGPT?"
- 73 Instagram, does your website still say 2025?
- 74 LinkedIn, what 50 cold emails taught us
- 75 Newsletter, "Can AI even read your website?" (Google says llms.txt isn't needed for Google Search, so read it with that in mind)
- 76 Note, copy for a Product Hunt listing
- 102 Instagram, ask AI who to hire in your town
- 103 LinkedIn, our fact check couldn't read "30th"
- 104 Blog post, "What should go on a small business FAQ page?"
- 105 Note, There's An AI For That listing (no free option there, $49 minimum)
- 132 LinkedIn, our free check asked AI about "Online" like it was a town
- 133 Newsletter, "Does your website tab just say Home?"
- 134 Note, G2 listing (free profile, steps in the note)
- 171 Note, Future Tools listing (free, form seen in full)

16 and 133 overlap (page titles), and so do 43 and 104 (FAQs). The three listing notes (134, 171, 76) are the quickest wins since they're free and each one is a link AI tools can read. If you only have five minutes, do those and reject the posts you'd never use.

## Funnel (from /api/growth/status)

| | Now | Last report (12-14) |
|---|---|---|
| Outreach emails sent, total | 125 | 100 |
| Free checks, total | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Paying or trialing | 1 | 1 |

Signups count every user row, test accounts included. The free check page loaded in 0.5 seconds this morning, and `email_blockers` is empty.

Honest read. 125 cold emails, 0 free checks. 50 of those used the new short email. Today's 25 make 75, and tomorrow's REVIEW is when I call it. If it's still 0 then, I'll treat inbox placement as the main suspect, not the wording.

## Anything you need to do

1. **Check inbox placement.** Send one test from the app to a Gmail address and see where it lands, and glance at the reply inbox and the sending dashboard for bounces. This is still the biggest unknown behind the 0, and I can't see it from here.
2. **Resend or reject email 122.**
3. **Look at the scheduled task's run history** for last night's missing runs (18:41 to 01:41, except 21:41).
4. **Approve or reject some of the 19 drafts**, listing notes first.
5. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - The landing site's step 01 and FAQ still say the free check needs a city. Suggested wording is in BACKLOG.md
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

10 small fixes. Tests went from 157 to 172, and every deploy came back healthy.
- **The free check reads what people type better.** "A plumber", "We are a bakery", "We are plumbers" or "Bakery." no longer turn into questions like "What's the best we are plumbers in Denver?". The "who AI named instead" list shows each business once across all three answers.
- **It fits online businesses better.** With no city, the "nothing to fix" note says "directories in your field" instead of "local directories".
- **The site audit and onboarding crawl are more accurate.** A canonical tag is found whatever its capitals, and one page linked several ways (www or not, /about and /about/, index.html) is read once, so the 8 page slots go to real pages like Services and Contact.
- **The fact check has fewer false alarms.** A site saying "seven days a week" now backs a draft's "7 days". The style check also catches owner "never say" words like "#1" and "100%".
- **No surprise charge from tracking.** Moving a weekly check to a slot already past this week now waits for next week instead of running a second paid check right away.

## Next three things I'll do

1. OUTREACH sends today's 25 on the same short email, to new towns and trades. Tomorrow's REVIEW compares free checks after 75 emails on it.
2. SOCIAL and CONTENT make one draft each at most while 19 wait. Today's SOCIAL picks a topic not already pending.
3. BUILD keeps to the free check path first, then the fact check. QA runs again tonight since last night's didn't.
