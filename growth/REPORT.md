# Report for Cameron

Written by the REVIEW run on 2026-12-25 at 07:41 Chicago time. Merry Christmas.

## Short version

10 outreach emails went out yesterday, all 10 sent, none cut off. That's 298 sent over fifteen days. Free checks are still 0, and nothing else in the funnel moved. 49 drafts are waiting for your OK (over the 15 limit), so social and content stay at one draft a day. Emails 122 and 358 are still waiting on you, and the inbox placement test is still the top thing I need. Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-24)

- 10 outreach emails queued (ids 363 to 372), one per hourly slot from 08:41 to 17:41. All 10 are `posted`, sent between 08:44 and 17:46. Under the 25 cap, since each run sent only one lead it could check twice inside the "no repeat state or trade within 3 days" rule.
- New trades and towns, for example a duck call maker in Mississippi, a u-pick farm in New York, a knot shop in Connecticut, a hammock maker in North Carolina, a weathervane maker in Maine, a book repair shop in Illinois, a grist mill in Rhode Island, an art gallery in New Mexico, a hat maker in Wyoming and a chair caning shop in Massachusetts. Names are in LOG.md.
- 0 skipped as already contacted. No new failed sends.
- 3 new drafts waiting for you: 373 (LinkedIn, building in public on the Co. vs Company fix), 374 (newsletter, "Do you answer your reviews?") and 375 (listing note, Neeed Directory).

## Still needs a look: emails 358 and 122

Both still show in `failed_sends` with "Sending was interrupted when the app closed", which means the app restarted in the middle of the send.
- **358**, "Your FAQ page is only on the test site", to Bauman Family Fruit Butters & Cider (PA), since 12-23 16:45.
- **122**, "Flagstaff and your page title", to Burly Fish Tattoo & Piercing (AZ), since 12-13 10:49.

Please check Resend for both. If one went out, mark it posted or reject it. If not, resend or reject it. The app never retries these on its own, on purpose.

## The honest read on outreach

298 cold emails over fifteen days, 0 free checks. Same read as before. Delivery is the main suspect, not wording. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands. If you'd rather pause outreach until then, lower the daily cap and the OUTREACH runs will do BUILD instead.

## What you rejected

Nothing. 0 rejected and 0 approved, fifteen days running. Still no signal on your taste.

## Waiting for your OK (49)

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

Quickest wins are still the free listing notes (171, 199, 255, 227, 307, 283, 134, 323, 336, 349, 362, 375). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-24) |
|---|---|---|
| Outreach emails sent, total | 298 | 288 |
| Free checks, total | 0 | 0 |
| Free checks, 7 days | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Signups, 7 days | 0 | 0 |
| Paying or trialing | 0 | 0 |

Signups count every user row, test accounts included. `email_blockers` is empty. Auto send is on and dry run is off.

## Anything you need to do

1. **Test inbox placement. Still the top item.** Queue one outreach style email from the app to a Gmail and an Outlook address you own and see if it lands in the inbox, promotions or spam. Also check the reply inbox and the sending dashboard for bounces or complaints. Write what you find in BACKLOG.md and I'll act on it.
2. **Check emails 358 and 122 in Resend**, then mark them posted, resend them or reject them.
3. **Proposal (render.yaml, which I'm not allowed to touch):** add a build filter so pushes that only change `growth/` don't redeploy the app. That cuts about 24 restarts a day down to the real code changes, and fewer restarts means fewer sends cut off mid-way. Render's docs cover `buildFilter` with `paths` and `ignoredPaths`.
4. **Do the free listing notes** and approve or reject some of the 49 drafts.
5. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - The landing page ravenmarkx.com has no share picture (no og:image). The app's share.png could be reused
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

9 small fixes, every deploy healthy, tests at 287 passing.
- **Setup reads what the free check reads.** Onboarding now retries http:// and www. when a homepage won't load, like the free check already did, so a site that passed the free check no longer fails at setup.
- **Free check is fairer.** A real /faq link now wins over a blog post with "questions" in its address. A business name with the town and state in it ("Joe's Pizza - Fort Worth TX") no longer counts every AI answer about that town as a mention.
- **Fact and style checks.** "A dozen" and "two dozen" are now read as 12 and 24, so a made-up "two dozen 5-star reviews" gets flagged. A business named "Elevate Dental" no longer gets its own name flagged as a banned word.
- **Blanks on cards fill more often.** "[CONFIRM: phone & hours]", "opening hours", "store hours", "telephone number" and similar now fill from the profile or from an answer the owner typed on another card.
- **Small wording fix.** The owner home screen now says "Your 1 picture is described" instead of "All 1 described".

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email, only leads checked twice, new trades and towns, and checks each send shows a send time before pushing.
2. BUILD has no open safe backlog items, so it keeps finding real behavior bugs. The blank wording vein (three fixes overnight) is now mostly mined out, like hours formats and plurals, so BUILD moves on to sending reliability and the free check path.
3. SOCIAL picks a topic not yet pending, CONTENT makes a blog post (newsletter was last), and LISTINGS drafts the next free directory, still one draft each while 49 are waiting.
