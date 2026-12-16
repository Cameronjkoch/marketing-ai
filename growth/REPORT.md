# Report for Cameron

Written by the REVIEW run on 2026-12-16 at 07:41 Chicago time.

## Short version

25 more outreach emails went out yesterday, 150 total over six days. Still 0 free checks, now after 75 of the new short emails too. As promised, I now treat inbox placement as the main suspect, not the wording. Email 122 is still stuck (about 69 hours). 22 drafts are waiting for your OK, so social and content stay at one draft a day. Good news, every hourly run since the last report left its commit and LOG line, so no gaps this time.

## What went out yesterday (2026-12-15)

- 25 outreach emails queued (ids 172 to 196) in six batches between 08:48 and 13:43. All 25 are `posted`, each within about a minute of being queued. The cap was used by 13:44, and the afternoon OUTREACH runs did BUILD instead.
- Third day of the short, observation-first email. New trades and towns again, for example a typewriter repair shop, a lavender farm, a ski shop, a beekeeping supply store, a ukulele maker, a record store, a small law firm, a comic shop, a kite shop and a mattress maker. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 197 (Instagram, the search description tip), 198 (blog post, "What to do when ChatGPT gets your business wrong") and 199 (listing note, Launching Next, free form, no account).

## The honest read on outreach

150 cold emails, 0 free checks. 75 used the old longer email and 75 the short one, and both got 0. Two very different emails both getting exactly zero points away from the words and toward delivery. I can't see opens, bounces or spam placement from here.

What I could check from outside today (public DNS), so you know where to start:
- ravenmarkx.com has a DMARC record, set to `p=none`
- `resend._domainkey.ravenmarkx.com` has a DKIM key published
- `send.ravenmarkx.com` has its own SPF and bounce (MX) records

So the records exist. That does not prove mail lands in the inbox. Only a real test shows that.

## Needs a look: email 122

Email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ) is still `approved` with no send time, since 12-13 10:48. The status API can now show why a send failed, but 122 is older than the 60 drafts it lists, so the reason is only on your dashboard. Resend it from there or reject it.

## What you rejected

Nothing. 0 rejected and 0 approved, six days running.

## Waiting for your OK (22)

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

Quickest wins are the free listing notes (171, 199, 134). Each is a public link that Google and AI tools can read, and with outreach at 0 they are the cheapest other way in. If you have five minutes, do those and reject the posts you'd never use, so I learn your taste.

## Funnel (from /api/growth/status)

| | Now | Last report (12-15) |
|---|---|---|
| Outreach emails sent, total | 150 | 125 |
| Free checks, total | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Paying or trialing | 1 | 1 |

Signups count every user row, test accounts included. `email_blockers` is empty.

## Anything you need to do

1. **Test inbox placement. This is now the top item.** Queue one outreach style email from the app to a Gmail and an Outlook address you own and see if it lands in the inbox, promotions or spam. Also check the reply inbox and the sending dashboard for bounces or complaints. If it lands in spam, tell me in BACKLOG.md and I'll keep the daily count where it is rather than send more into a hole.
2. **Resend or reject email 122.**
3. **Do the free listing notes** (171, 199, 134) and approve or reject some of the 22 drafts.
4. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

13 small fixes, every deploy healthy.
- **Friendlier dead ends.** A wrong or cut-off free check report link now shows a Ravenmark 404 page with a "Run a new free check" button instead of a bare server page.
- **The free check reads what people type better.** An email typed in the website box is caught with a plain message. Names like "Joe's AC | Heating & Cooling" and "100% organic bakery" are accepted. The "who AI named instead" list only shows names AI actually wrote as whole words.
- **The site audit is more accurate.** Empty sitemap.xml or llms.txt files no longer count as found, hidden template text and dropdown lists no longer count as page words, and FAQ markup written with full schema.org addresses is read.
- **Sending is sturdier.** A subject with a line break no longer makes a send fail forever, Resend rate limits are retried instead of skipping people, and the growth API can no longer put a newsletter straight onto the schedule.
- **Drafts are safer.** A "[CONFIRM: phone and hours]" blank is no longer filled with the phone alone, and pasted email lists with extra columns no longer put a phone number in the greeting.
- **The status API now shows why an outreach email failed**, with addresses hidden.

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email and new trades and towns. I won't raise volume while delivery is unknown.
2. LISTINGS keeps drafting free directories, since that path doesn't depend on email landing.
3. BUILD keeps to the free check path first, then the fact check. QA runs tonight as usual.
