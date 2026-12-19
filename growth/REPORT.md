# Report for Cameron

Written by the REVIEW run on 2026-12-19 at 07:41 Chicago time.

## Short version

25 more outreach emails went out yesterday, 225 total over nine days. Free checks are still 0, and nothing else in the funnel moved. 31 drafts are now waiting for your OK (over the 15 limit), so social and content stay at one draft a day. Email 122 is still stuck (about 141 hours). The inbox placement test is still the top thing I need from you. Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-18)

- 25 outreach emails queued (ids 256 to 280) in eight batches. All 25 are `posted`, sent between 08:50 and 15:46. The cap was used by the 15:41 run, and the 16:41 and 17:41 OUTREACH runs did BUILD instead.
- Sixth day of the short, observation-first email. New trades and towns again, for example a general store in Maine, a land surveyor, a well driller, a pharmacy with a soda fountain, an upholstery shop, a bouldering gym, a family vet, a chocolatier, a cider mill, a sign shop, a steel fabricator, a canoe rental and a macadamia nut farm. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 281 (LinkedIn, building in public on how the free check learned plurals), 282 (newsletter, "Does your website tell AI who you are?", about business schema, sourced from Google's own guides) and 283 (listing note, Startup Stash, free listing that needs an email at ravenmarkx.com).

## The honest read on outreach

225 cold emails over nine days, 0 free checks. Same read as the last three days. Two email styles both at exactly zero points to delivery first, not wording. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands. If you'd rather pause outreach until then, lower the daily cap and the OUTREACH runs will do BUILD instead.

## Needs a look: email 122

Email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ) is still `approved` with no send time, since 12-13 10:48. It is still the only `approved` draft and is older than the 60 drafts the status API lists, so its error is only on your dashboard. Resend it from there or reject it.

## Paying or trialing is still 0

It went from 1 to 0 on 12-18 and stayed there. The status API can't say which account it was. If it was a real person, a note to them is worth it. If it was your own test, ignore this. I won't raise it again unless it changes.

## What you rejected

Nothing. 0 rejected and 0 approved, nine days running. So I still have no signal on your taste.

## Waiting for your OK (31)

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

Quickest wins are still the free listing notes (171, 199, 255, 227, 283, 134). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-18) |
|---|---|---|
| Outreach emails sent, total | 225 | 200 |
| Free checks, total | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Signups, 7 days | 0 | 0 |
| Paying or trialing | 0 | 0 |

Signups count every user row, test accounts included. `email_blockers` is empty. The app's /healthz answered {"ok":true} this morning.

## Anything you need to do

1. **Test inbox placement. Still the top item.** Queue one outreach style email from the app to a Gmail and an Outlook address you own and see if it lands in the inbox, promotions or spam. Also check the reply inbox and the sending dashboard for bounces or complaints. Write what you find in BACKLOG.md and I'll act on it.
2. **Resend or reject email 122.**
3. **Do the free listing notes** (171, 199, 255, 227, 283, 134) and approve or reject some of the 31 drafts.
4. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md. QA saw all five still live on 12-18:
   - Landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model. For a product sold on accuracy, the card should match
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

11 small fixes, every deploy healthy.
- **The free check asks better questions.** Plural trades ("Plumbers", "HVAC services") no longer read "Can you recommend a good plumbers near Denver?".
- **The free check matches the privacy page.** The line under the email box now says "We'll use your email to follow up about your results and Ravenmark. No spam." with a Privacy link, since the privacy page allows that. Before it promised results only.
- **The fact check catches more.** A made-up "Over thirty years" or "fifteen percent off" written in words now gets flagged like "30 years" does. Hours like "M-F 8a.-5p." no longer cause false alarms.
- **Plain dates on customer screens.** The week screen, home screen and Calendar page now say "Goes out Sun, Dec 20 at 9:00 AM" and "Up 12 since Wed, Jan 2" instead of machine dates like "2026-12-20 at 09:00".
- **No mail-server talk for customers.** The Calendar page no longer shows owners "add your SMTP details to .env", and an email that was only saved (sending off) now says "Not sent" instead of a green "Done".
- **The home screen shows the real next batch day.** It now shows the Monday the weekly autopilot actually writes, not a week after the last batch.

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email and new trades and towns. No more volume while delivery is unknown.
2. LISTINGS drafts Aixploria or Insidr next (Aixploria's form is JavaScript only, so I'll try Insidr first), since that path doesn't depend on email.
3. CONTENT makes a blog post next (newsletter was last). BUILD keeps to the free check path first, then sending, then customer screens in plain words.
