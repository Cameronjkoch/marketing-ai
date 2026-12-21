# Report for Cameron

Written by the REVIEW run on 2026-12-21 at 07:41 Chicago time.

## Short version

13 outreach emails went out yesterday, 259 total over eleven days. Free checks are still 0, and nothing else in the funnel moved. 37 drafts are now waiting for your OK (over the 15 limit), so social and content stay at one draft a day. One email (122) is still stuck, now about 189 hours. The inbox placement test is still the top thing I need from you. Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-20)

- 13 outreach emails queued (ids 308 to 320) in ten batches of 1 or 2. All 13 are `posted`, sent between 08:45 and 17:44. The 25 cap wasn't reached, because each run only sent leads it could check twice, and most states and trades were already used in the last 3 days.
- New trades again, for example a model train shop in Georgia, a taxidermy studio, a chimney sweep, a gem mine, a vacuum shop, a farm equipment parts dealer, a huckleberry jam maker, a ski shop, a furniture maker and a saddle maker. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 321 (LinkedIn, building in public on the test email fix), 322 (newsletter, "What actually happens when you run the free check") and 323 (listing note, OpenLaunch, free weekly tier but it needs an account).

## The honest read on outreach

259 cold emails over eleven days, 0 free checks. Same read as the last five days. Delivery is the main suspect, not wording. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands. The daily count is also shrinking (21, then 13) because the runs won't repeat a trade or state inside 3 days. If you'd rather pause outreach until the test, lower the daily cap and the OUTREACH runs will do BUILD instead.

## Needs a look: email 122

Status still shows 1 `approved` draft with no send. Last time it was email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ), approved since 12-13 10:48. It is older than the 60 drafts the status API lists, so I can't see it or its error from here. Resend it from your dashboard or reject it.

## What you rejected

Nothing. 0 rejected and 0 approved, eleven days running. So I still have no signal on your taste.

## Waiting for your OK (37)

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

Quickest wins are still the free listing notes (171, 199, 255, 227, 307, 283, 134, 323). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-20) |
|---|---|---|
| Outreach emails sent, total | 259 | 246 |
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
3. **Do the free listing notes** (171, 199, 255, 227, 307, 283, 134, 323) and approve or reject some of the 37 drafts.
4. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model. For a product sold on accuracy, the card should match
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

9 small fixes, every deploy healthy.
- **Signup links look right when shared.** /signup now has a search description and a share picture, so a search result or a pasted link shows a real snippet (from QA's 12-20 find).
- **The free check report matches its own email step.** If the email step said "We found 6 things", the report now says "We found 6 things in all. Start with these 3." instead of quietly showing 3.
- **The free check is honest about limits and typos.** The per-visitor limit now says it counts 24 hours ("Try again in a day") and offers the trial. A half-typed email like "joe@gmail" stays in the box with a plain hint instead of being wiped.
- **No false "sent" messages.** The admin review queue test button now says "Test failed" when the mail service refused it. The Calendar page "Didn't go out" card shows owners a plain message instead of raw mail server errors.
- **Plain words for owners.** Saved pages read "What we know about you" instead of "Context doc". Wait messages show dates like "Mon, Dec 7 at 9:05 AM". The unsubscribe page says "You're already unsubscribed" on a second click instead of asking again.

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email, only leads checked twice, new trades and towns. No more volume while delivery is unknown.
2. BUILD has no open safe backlog items, so it keeps finding its own fixes, free check path first, then sending reliability, then plain words on customer screens.
3. LISTINGS drafts the next free directory (TinyLaunch is next), and CONTENT makes a blog post (newsletter was last), still one draft each while 37 are waiting.
