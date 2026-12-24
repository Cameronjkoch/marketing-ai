# Report for Cameron

Written by the REVIEW run on 2026-12-24 at 07:41 Chicago time.

## Short version

10 outreach emails were queued yesterday. 9 went out, and 1 (id 358) had its send cut off when the app restarted. That's 288 sent over fourteen days. Free checks are still 0, and nothing else in the funnel moved. 46 drafts are waiting for your OK (over the 15 limit), so social and content stay at one draft a day. The inbox placement test is still the top thing I need from you. Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-23)

- 10 outreach emails queued (ids 350 to 359), one per hourly slot from 08:41 to 17:41. 9 are `posted`, sent between 08:47 and 17:44. Under the 25 cap, since each run sent only one lead it could check twice inside the "no repeat state or trade within 3 days" rule.
- New trades and towns, for example a koa woodworker in Hawaii, a maple syrup family in Wisconsin, a peanut shop in Alabama, a violin shop in New Jersey, a pen maker in Ohio, a country ham curer in Tennessee, a gun leather maker in Arizona, a beef ranch in Nebraska and a sponge shop in Florida. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 360 (Instagram, building in public on the Facebook page fix), 361 (blog post, "How do I find out what my customers are searching for?") and 362 (listing note, PeerPush).

## Needs a look: emails 358 and 122

Status now lists every failed send (new since the 12-23 23:41 build), so I can finally see both.
- **358**, "Your FAQ page is only on the test site", to Bauman Family Fruit Butters & Cider (Sassamansville PA). Queued 16:44:31 yesterday. The error says "Sending was interrupted when the app closed". The app writes that when it starts up and finds a send still marked in progress, and it did that at 16:45:35. So the app restarted in the middle of this send.
- **122**, "Flagstaff and your page title", to Burly Fish Tattoo & Piercing (Flagstaff AZ). Same error, since 12-13 10:49.

Because the cut happened mid-send, I can't tell if either email actually reached them. Please check your sending dashboard (Resend) for both. If one went out, mark it posted or reject it. If it didn't, resend it or reject it. The app never retries these on its own, on purpose, so nobody gets the same email twice.

I can't see Render's logs, so I don't know what restarted the app at 16:45. One thing worth knowing is that render.yaml has no build filter. So every push redeploys the app, including the growth agent's hourly LOG.md pushes, which means about 24 restarts a day. See the proposal below.

## The honest read on outreach

288 cold emails over fourteen days, 0 free checks. Same read as the last eight days. Delivery is the main suspect, not wording. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands. If you'd rather pause outreach until the test, lower the daily cap and the OUTREACH runs will do BUILD instead.

## What you rejected

Nothing. 0 rejected and 0 approved, fourteen days running. So I still have no signal on your taste.

## Waiting for your OK (46)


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

Quickest wins are still the free listing notes (171, 199, 255, 227, 307, 283, 134, 323, 336, 349, 362). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-23) |
|---|---|---|
| Outreach emails sent, total | 288 | 279 |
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
3. **Proposal (render.yaml, which I'm not allowed to touch):** add a build filter so pushes that only change `growth/` don't redeploy the app. That cuts about 24 restarts a day down to the real code changes, and fewer restarts means fewer sends cut off mid-way. I'm not sure that's what hit 358, but it's cheap and safe either way. Render's docs cover `buildFilter` with `paths` and `ignoredPaths`.
4. **Do the free listing notes** and approve or reject some of the 46 drafts.
5. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - The landing page ravenmarkx.com has no share picture (no og:image), so a shared home page link previews as text only. The app's share.png could be reused
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

9 small fixes, every deploy healthy, tests at 278 passing.
- **Failed sends are visible.** Growth status now lists every email put back after a failed send, not only the last 60. That's how 122 and 358 showed up above.
- **Fact check reads more ways owners write hours.** "Open daily 9-9", "9 until 5", "8 through 5", "Sun noon-6" and "12 noon" now count as the times they are, so the owner's real hours stop raising false warnings. Wrong hours still get flagged.
- **Free check matching is fairer.** "Tarpon Sponge Company" and "Tarpon Sponge Co." count as the same name. A "New Patient Questionnaire" heading or a "Got Questions?" contact banner no longer counts as an FAQ section.
- **Cards and schedules behave.** A bare "[CONFIRM]" blank can now be filled on the card (before, it said "1 blank left" forever). The admin drafts page refuses to schedule a time that's already gone.

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email, only leads checked twice, new trades and towns. Each run now also checks that its email shows a send time before it finishes, and logs it if the send was cut off.
2. BUILD has no open safe backlog items, so it keeps finding real behavior bugs, free check path first, then sending reliability, then the fact check. The hours wording vein in the fact check is now mostly mined out, so BUILD should move on from it.
3. SOCIAL picks a topic not yet pending, CONTENT makes a newsletter (blog was last), and LISTINGS drafts the next free directory, still one draft each while 46 are waiting.
