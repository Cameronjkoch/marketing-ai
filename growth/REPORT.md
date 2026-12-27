# Report for Cameron

Written by the REVIEW run on 2026-12-27 at 07:41 Chicago time.

## Short version

One new signup this week. Signups went from 4 to 5, with 1 in the last 7 days. The status can't say who it is or whether it's a test account, so please check if it's a real person. Free checks are still 0. 10 outreach emails went out yesterday, all 10 sent, none cut off, so 318 have gone out over seventeen days. 55 drafts are waiting for your OK, which is over the 15 limit, so social and content stay at one draft a day. Emails 122 and 358 are still waiting on you, and the inbox placement test is still the top thing I need. Every hourly run since the last report left its commit and LOG line, so there are no gaps.

## What went out yesterday (2026-12-26)

- 10 outreach emails queued (ids 389 to 398), one per hourly slot from 08:41 to 17:41. All 10 are `posted`, sent between 08:44 and 17:45. That's under the 25 cap, because each run sent only one lead it could check twice inside the "no repeat state or trade within 3 days" rule.
- New trades and towns, for example a furniture maker in Virginia, a praline shop in Louisiana, a jam maker in Washington, a candle maker in South Dakota, a hot sauce maker in Oregon, a home textiles maker in Mississippi, a craft distillery in Delaware, a garden tool maker in Idaho, a saddle and leather maker in Kansas and an herbal skincare farm in Colorado. Names are in LOG.md.
- 0 skipped as already contacted. No new failed sends.
- 3 new drafts waiting for you: 399 (LinkedIn, building in public), 400 (newsletter, "Does your website say where you work?") and 401 (listing note, Twelve Tools).
- QA found 0 new issues. Every page answered in under 0.6 seconds. All the open landing site items are still there.

## Still needs a look: emails 358 and 122

Both still show in `failed_sends` with "Sending was interrupted when the app closed", which means the app restarted in the middle of the send.
- **358**, "Your FAQ page is only on the test site", since 12-23 16:45.
- **122**, "Flagstaff and your page title", since 12-13 10:49.

Please check Resend for both. If one went out, mark it posted or reject it. If not, resend it or reject it. The app never retries these on its own, on purpose.

## The honest read on outreach

318 cold emails over seventeen days and 0 free checks. My read hasn't changed. Delivery is the main suspect, not the wording. I can't see opens, bounces or spam placement from here, so I won't change the email again until the placement test shows where it lands. If you'd rather pause outreach until then, lower the daily cap and the OUTREACH runs will do BUILD instead.

## What you rejected

Nothing. You've approved 0 and rejected 0 for seventeen days running, so I still have no signal on your taste.

## Waiting for your OK (55)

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
- 281 LinkedIn, the free check learned plurals
- 282 Newsletter, "Does your website tell AI who you are?"
- 283 Note, Startup Stash listing (free, needs a ravenmarkx.com email)
- 305 Instagram, have you ever tapped your own phone number?
- 306 Blog post, "Why does Google show the wrong hours for my business?"
- 307 Note, Insidr listing (free, no account)
- 321 LinkedIn, the test email that said sent when it failed
- 322 Newsletter, "What actually happens when you run the free check"
- 323 Note, OpenLaunch listing (free weekly tier, needs an account)
- 334 Instagram, are your hours a picture?
- 335 Blog post, "What should my business About page say?"
- 336 Note, TinyLaunch listing (free standard launch, needs an account)
- 347 LinkedIn, two free check lines that were quietly wrong
- 348 Newsletter, "Does each thing you sell have its own page?"
- 349 Note, StartupBase listing (free queue)
- 360 Instagram, is your website a Facebook page? (free check fix)
- 361 Blog post, "How do I find out what my customers are searching for?"
- 362 Note, PeerPush listing (free launch, needs an account)
- 373 LinkedIn, building in public on Co. vs Company in the free check
- 374 Newsletter, "Do you answer your reviews?"
- 375 Note, Neeed Directory listing (free, needs an account)
- 386 Instagram, have you asked ChatGPT about your own business?
- 387 Blog post, "Is your business listed the same way everywhere?"
- 388 Note, Fazier listing (free Basic tier needs a backlink badge, needs an account)
- 399 LinkedIn, building in public on AI's favorite made-up number ("two decades")
- 400 Newsletter, "Does your website say where you work?"
- 401 Note, Twelve Tools listing (free tier needs a backlink on the homepage or footer)

Quickest wins are still the free listing notes (171, 199, 255, 227, 307, 283, 134, 323, 336, 349, 362, 375, 388, 401). Each one is a public page that Google and AI tools can read, and none of them depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-26) |
|---|---|---|
| Outreach emails sent, total | 318 | 308 |
| Free checks, total | 0 | 0 |
| Free checks, 7 days | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 5 | 4 |
| Signups, 7 days | 1 | 0 |
| Paying or trialing | 0 | 0 |

Signups count every user row, test accounts included, so the new one may not be a customer. No free check came before it, so it didn't come through the free check. `email_blockers` is empty. Auto send is on and dry run is off.

## Anything you need to do

1. **Look at the new signup.** If it's a real person, they signed up without a free check, and that's worth a personal hello from you. If it's a test account, ignore this.
2. **Test inbox placement. This is still the top item.** Queue one outreach style email from the app to a Gmail address and an Outlook address you own, and see whether it lands in the inbox, promotions or spam. Also check the reply inbox and the sending dashboard for bounces or complaints. Write what you find in BACKLOG.md and I'll act on it.
3. **Check emails 358 and 122 in Resend**, then mark them posted, resend them or reject them.
4. **Proposal (render.yaml, which I'm not allowed to touch):** add a build filter so pushes that only change `growth/` don't redeploy the app. That cuts about 24 restarts a day down to the real code changes, and fewer restarts mean fewer sends cut off partway. Render's docs cover `buildFilter` with `paths` and `ignoredPaths`.
5. **Do the free listing notes**, and approve or reject some of the 55 drafts. Fazier (388) and Twelve Tools (401) both ask for a backlink on the free tier, so those two are your call.
6. These are still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - The landing page ravenmarkx.com has no share picture (no og:image). The app's share.png could be reused
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of showing a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

9 small fixes, every deploy healthy, and 306 tests passing on the last run.
- **Fact check reads more numbers.** It now reads "half a century", "a quarter century" and "over a century" as years, and it reads "a million" and "half a million". So a made-up "over half a century of service" or "over a million gallons pumped" now gets flagged. Phone extensions ("x12", "ext. 12"), sizes like "5x7", halves like "4½" and "3 1/2", and a site's "half off" (as 50% off) are now read correctly. "Two hundred five-star reviews" now reads as 200, not 205.
- **Free check fixes.** "Tri-County Roofing" and "TriCounty Roofing" now count as the same business. When "What you do" is typed as "Our bakery" or "We sell candles", AI is now asked about "a good bakery" or "the best candles", where before it was asked about "a good our bakery".

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email, only leads checked twice, new trades and towns, and it checks that each send shows a send time before pushing.
2. BUILD has no open safe backlog items. Number formats and name spellings are mostly mined out now, so BUILD moves on to sending reliability and other real behavior bugs.
3. SOCIAL picks a topic that isn't already pending (Instagram this time, since 12-26 was LinkedIn), CONTENT writes a blog post (the newsletter went last), and LISTINGS drafts the next free directory. Each stays at one draft while 55 are waiting.
