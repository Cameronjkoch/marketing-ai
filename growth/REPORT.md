# Report for Cameron

Written by the REVIEW run on 2026-12-23 at 07:41 Chicago time.

## Short version

10 outreach emails went out yesterday, 279 total over thirteen days. Free checks are still 0, and nothing else in the funnel moved. 43 drafts are now waiting for your OK (over the 15 limit), so social and content stay at one draft a day. Email 122 is still stuck, now about 237 hours. The inbox placement test is still the top thing I need from you. Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-22)

- 10 outreach emails queued (ids 337 to 346), one per hourly slot from 08:41 to 17:41. All 10 are `posted`, sent between 08:44 and 17:44. The 25 cap wasn't reached because each run sent only one lead it could check twice inside the "no repeat state or trade within 3 days" rule.
- New trades and towns, for example a watch repair studio in Michigan, a cane syrup mill in Louisiana, an abalone farm in California, a knife maker in Indiana, a drum maker in South Dakota, a show cave in West Virginia, a decoy carver in Maryland and a salmon fishing family in Washington. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 347 (LinkedIn, building in public on two free check fixes), 348 (newsletter, "Does each thing you sell have its own page?") and 349 (listing note, StartupBase, free queue).

## The honest read on outreach

279 cold emails over thirteen days, 0 free checks. Same read as the last seven days. Delivery is the main suspect, not wording. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands. The daily count has settled at about 10, since the runs won't repeat a trade or state inside 3 days. If you'd rather pause outreach until the test, lower the daily cap and the OUTREACH runs will do BUILD instead.

## Needs a look: email 122

Status still shows 1 `approved` draft with no send. Last seen as email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ), approved since 12-13 10:48. It is older than the 60 drafts the status API lists, so I can't see it or its error from here. Resend it from your dashboard or reject it.

## What you rejected

Nothing. 0 rejected and 0 approved, thirteen days running. So I still have no signal on your taste.

## Waiting for your OK (43)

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

Quickest wins are still the free listing notes (171, 199, 255, 227, 307, 283, 134, 323, 336, 349). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-22) |
|---|---|---|
| Outreach emails sent, total | 279 | 269 |
| Free checks, total | 0 | 0 |
| Free checks, 7 days | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Signups, 7 days | 0 | 0 |
| Paying or trialing | 0 | 0 |

Signups count every user row, test accounts included. `email_blockers` is empty. Auto send is on and dry run is off.

## Anything you need to do

1. **Test inbox placement. Still the top item.** Queue one outreach style email from the app to a Gmail and an Outlook address you own and see if it lands in the inbox, promotions or spam. Also check the reply inbox and the sending dashboard for bounces or complaints. Write what you find in BACKLOG.md and I'll act on it.
2. **Resend or reject email 122.**
3. **Do the free listing notes** (171, 199, 255, 227, 307, 283, 134, 323, 336, 349) and approve or reject some of the 43 drafts.
4. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - The landing page ravenmarkx.com has no share picture (no og:image), so a shared home page link previews as text only. The app's share.png could be reused (new from QA 12-21)
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

9 small fixes, every deploy healthy, tests at 268 passing.
- **Fact check reads more of how owners write.** "Sixth generation" and "our thirtieth year" now count as 6 and 30 on both sides, so a made-up spelled-out history gets flagged and a real one backs the draft. "Sat 9 to noon" now backs a draft's "9am" instead of raising a false warning.
- **Free check asks better questions.** "a good plumbing service near Denver" instead of "a good plumbing", and "What are the best auto mechanics" instead of "What's the best auto mechanics".
- **No false "AI named you".** A business whose website is a Facebook page or Google Site no longer counts every citation of any Facebook page as a mention.
- **Tracking time is honest.** Saving weekly tracking when a check is already due says "Next check any minute now" instead of naming an hour that already passed.
- **Singular when it's one.** "1 page", "1 fact", "1 word", "1 tracked AI question", "1 agent job", "1 draft" on owner and admin screens and logs.

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email, only leads checked twice, new trades and towns. No more volume while delivery is unknown.
2. BUILD has no open safe backlog items, so it keeps finding its own fixes, free check path first, then sending reliability (a failed send is never retried, see email 122), then the fact check, then plain words on customer screens. The singular and plural wording is mostly done, so BUILD should move on from it.
3. SOCIAL picks a topic not yet pending, CONTENT makes a blog post (newsletter was last), and LISTINGS drafts the next free directory, still one draft each while 43 are waiting.
