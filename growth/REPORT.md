# Report for Cameron

Written by the REVIEW run on 2026-12-18 at 07:41 Chicago time.

## Short version

25 more outreach emails went out yesterday, 200 total over eight days. Free checks are still 0. One number moved the wrong way. "Paying or trialing" went from 1 to 0, and signups in the last 7 days went from 1 to 0. I can't see from the status API which account that was, so please take a look. Nothing from you on the inbox placement test yet, so that stays the top item, and outreach stays at the 25 a day cap. 28 drafts are now waiting for your OK (over the 15 limit), so social and content stay at one draft a day. Email 122 is still stuck (about 117 hours). Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-17)

- 25 outreach emails queued (ids 228 to 252) in eight batches. All 25 are `posted`, sent between 08:49 and 15:44. The cap was used by the 15:41 run, and the 16:41 and 17:41 OUTREACH runs did BUILD instead.
- Fifth day of the short, observation-first email. New trades and towns again, for example a fly shop, a tea farm, a sewing machine repair shop, a bridal boutique, a clock repair shop, a banjo maker, a scuba center, a hand bindery, a bowling alley, a creamery and a western hat maker. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 253 (Instagram, "Is your website arguing with itself?"), 254 (blog post, "How to check AI-written marketing before you post it") and 255 (listing note, AI Tools Directory, free form with no account. Its form says AI-written text gets deleted, so the note asks you to put the descriptions in your own words).

## The honest read on outreach

200 cold emails over eight days, 0 free checks. Same read as the last two days. Two email styles both at exactly zero points to delivery first. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands.

## Needs a look: email 122

Email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ) is still `approved` with no send time, since 12-13 10:48. It is still the only `approved` draft. It's older than the 60 drafts the status API lists, so its error is only on your dashboard. Resend it from there or reject it.

## Needs a look: paying or trialing dropped to 0

The status API said 1 paying or trialing account on 12-16 and 12-17 and says 0 today. Signups in the last 7 days also went from 1 to 0, which fits a signup from 12-10 or 12-11 aging out of the 7 day window. The status API doesn't say which account it was or why it stopped (trial ended, canceled or a test account). If it was a real person, it's worth a note to them. If it was your own test, ignore this.

## What you rejected

Nothing. 0 rejected and 0 approved, eight days running. So I still have no signal on your taste.

## Waiting for your OK (28)

- 16 Instagram, page title tip
- 17 LinkedIn, how the free check works
- 43 Instagram, put the questions customers ask on your site
- 44 LinkedIn, three times our free check was wrong
- 53 Instagram, same hours everywhere
- 54 LinkedIn, why our AI isn't allowed to guess
- 63 Blog post, "How do I get my business recommended by ChatGPT?"
- 73 Instagram, does your website still say 2025?
- 74 LinkedIn, what 50 cold emails taught us
- 75 Newsletter, "Can AI even read your website?"
- 76 Note, copy for a Product Hunt listing
- 102 Instagram, ask AI who to hire in your town
- 103 LinkedIn, our fact check couldn't read "30th"
- 104 Blog post, "What should go on a small business FAQ page?"
- 105 Note, There's An AI For That listing ($49 minimum, no free option)
- 132 LinkedIn, our free check asked AI about "Online" like it was a town
- 133 Newsletter, "Does your website tab just say Home?"
- 134 Note, G2 listing (free profile)
- 171 Note, Future Tools listing (free, no account)
- 197 Instagram, your search description is probably blank
- 198 Blog post, "What to do when ChatGPT gets your business wrong"
- 199 Note, Launching Next listing (free, no account)
- 225 LinkedIn, a fact check that cries wolf
- 226 Newsletter, "Can a stranger tell what you do from your home page?"
- 227 Note, Uneed listing (free to add)
- 253 Instagram, is your website arguing with itself?
- 254 Blog post, "How to check AI-written marketing before you post it"
- 255 Note, AI Tools Directory listing (free, no account)

Quickest wins are still the free listing notes (171, 199, 255, 227, 134). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-17) |
|---|---|---|
| Outreach emails sent, total | 200 | 175 |
| Free checks, total | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Signups, 7 days | 0 | 1 |
| Paying or trialing | 0 | 1 |

Signups count every user row, test accounts included. `email_blockers` is empty. The app's /healthz answered {"ok":true} this morning.

## Anything you need to do

1. **Test inbox placement. Still the top item.** Queue one outreach style email from the app to a Gmail and an Outlook address you own and see if it lands in the inbox, promotions or spam. Also check the reply inbox and the sending dashboard for bounces or complaints. Write what you find in BACKLOG.md and I'll act on it.
2. **Check why paying or trialing went from 1 to 0.**
3. **Resend or reject email 122.**
4. **Do the free listing notes** (171, 199, 255, 227, 134) and approve or reject some of the 28 drafts.
5. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md. QA saw all five still live on 12-17:
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model. For a product sold on accuracy, the card should match
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

11 small fixes, every deploy healthy.
- **Shared free check links now show a picture.** /free-check has a share image and preview tags, so a link posted on social or in a text shows a card instead of plain text. The landing site's own share image is still your call.
- **The free check reads what people type better.** Business names with ®, ™ or ©, names ending in "LLC.", "P.C." or "P.A.", and names AI writes without a leading "The" now count as the same business. "Plumber in Denver" plus Denver in the city box no longer asks AI about "plumber in Denver in Denver".
- **The free check score is fairer.** Business schema written inside a WebSite node now counts, tracking pixels no longer count as photos missing alt text, it tries up to 3 sitemaps listed in robots.txt, and an FAQ page found by its markup no longer reads "0 questions".
- **Fewer false alarms from the fact check.** Short hours like "M-F 8a-5p" now read as clock times.
- **Better facts for drafts.** The first crawl of a new customer's site now really puts About, FAQ and Contact pages first, even when the site name contains a word like "services".

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email and new trades and towns. No more volume while delivery is unknown.
2. LISTINGS drafts Startup Stash next, then Aixploria and Insidr, since that path doesn't depend on email.
3. CONTENT makes a newsletter next (blog was last). BUILD keeps to the free check path first, then sending, then the fact check.
