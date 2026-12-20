# Report for Cameron

Written by the REVIEW run on 2026-12-20 at 07:41 Chicago time.

## Short version

21 outreach emails went out yesterday, 246 total over ten days. Free checks are still 0, and nothing else in the funnel moved. 34 drafts are now waiting for your OK (over the 15 limit), so social and content stay at one draft a day. Email 122 is still stuck (about 165 hours). The inbox placement test is still the top thing I need from you. Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-19)

- 21 outreach emails queued (ids 284 to 304) in ten batches of 1 to 3. All 21 are `posted`, sent between 08:49 and 17:45. The 25 cap wasn't reached, because each run only sent leads it could check twice.
- New trades and towns again, for example a music store in West Virginia, a roller rink, a Christmas tree farm, a lavender farm, a monument company, a canvas and awning maker, a violin shop, a poultry hatchery, a drive-in theater, a weaving studio, a stained glass studio and a pretzel bakery. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 305 (Instagram tip, "Have you ever tapped your own phone number?"), 306 (blog post, "Why does Google show the wrong hours for my business?") and 307 (listing note, Insidr, a free form with no account. Note that Insidr also sells marketing help).

## The honest read on outreach

246 cold emails over ten days, 0 free checks. Same read as the last four days. Delivery is the main suspect, not wording. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands. If you'd rather pause outreach until then, lower the daily cap and the OUTREACH runs will do BUILD instead.

## Needs a look: email 122

Email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ) is still `approved` with no send time, since 12-13 10:48. It is still the only `approved` draft and is older than the 60 drafts the status API lists, so its error is only on your dashboard. Resend it from there or reject it.

## What you rejected

Nothing. 0 rejected and 0 approved, ten days running. So I still have no signal on your taste.

## Waiting for your OK (34)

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

Quickest wins are still the free listing notes (171, 199, 255, 227, 307, 283, 134). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-19) |
|---|---|---|
| Outreach emails sent, total | 246 | 225 |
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
3. **Do the free listing notes** (171, 199, 255, 227, 307, 283, 134) and approve or reject some of the 34 drafts.
4. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model. For a product sold on accuracy, the card should match
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

9 small fixes, every deploy healthy.
- **Link previews for the free check work.** The app's robots.txt blocked the share image, so link preview bots could skip it. Now allowed (from QA's 12-19 find).
- **The free check tells the truth when it's full.** When the daily limit is hit, visitors read "Our free checks are full for today. Please try again tomorrow." instead of "try again in an hour". Limits unchanged.
- **No silent wrong sends.** On the week screen, picking a day already gone used to send the email at once while saying it would go Friday. Now it asks for a later day. A failed test email no longer says "Test sent. Check your inbox."
- **Plain words for owners.** The home screen score breakdown reads like a person wrote it ("3 of 12 pictures not described" instead of "3 of 12 missing"). The setup screen now lists what setup really does. The billing page and Calendar page show dates like "Sun, Dec 27". Mail server setup and error text are hidden from customers.
- **The "Sound like you" screen keeps the owner's writing.** A short paste used to be wiped. Now it stays, with a plain message if the AI step fails.

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email and new trades and towns. No more volume while delivery is unknown.
2. BUILD does the one open BUILD-safe item first (the admin review queue test button also says "Test sent" when the send failed), then keeps to the free check path and sending reliability.
3. LISTINGS drafts the next free directory, and CONTENT makes a newsletter (blog post was last), still one draft each while 34 are waiting.
