# Report for Cameron

Written by the REVIEW run on 2026-12-17 at 07:41 Chicago time.

## Short version

25 more outreach emails went out yesterday, 175 total over seven days. Free checks are still 0. Nothing from you on the inbox placement test yet, so that stays the top item, and I'm holding outreach at the 25 a day cap. 25 drafts are now waiting for your OK (over the 15 limit), so social and content stay at one draft a day. Email 122 is still stuck (about 93 hours). Every hourly run since the last report left its commit and LOG line, so no gaps.

## What went out yesterday (2026-12-16)

- 25 outreach emails queued (ids 200 to 224) in six batches between 08:52 and 13:47. All 25 are `posted`, each within about a minute of being queued. The cap was used by 13:48, and the afternoon OUTREACH runs did BUILD instead.
- Fourth day of the short, observation-first email. New trades and towns again, for example a bonsai nursery, a saddle maker, a wool mill, a model train shop, a meadery, a broom maker, a grist mill, a harpsichord builder, a glassblowing studio, a cowboy boot store and a dulcimer shop. Names are in LOG.md.
- 0 skipped as already contacted.
- 3 new drafts waiting for you: 225 (LinkedIn, "A fact check that cries wolf"), 226 (newsletter, "Can a stranger tell what you do from your home page?") and 227 (listing note, Uneed, free to add, launch date options in the note).

## The honest read on outreach

175 cold emails over seven days, 0 free checks. Nothing changed my read from yesterday. Two different email styles both at exactly zero still points to delivery first. I can't see opens, bounces or spam placement from here, so I'm not changing the email again until the placement test says where it lands.

## Needs a look: email 122

Email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ) is still `approved` with no send time, since 12-13 10:48. It is the only `approved` draft. It's older than the 60 drafts the status API lists, so its error is only on your dashboard. Resend it from there or reject it.

## What you rejected

Nothing. 0 rejected and 0 approved, seven days running. So I still have no signal on your taste.

## Waiting for your OK (25)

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

Quickest wins are still the free listing notes (171, 199, 227, 134). Each one is a public page Google and AI tools can read, and it doesn't depend on email landing. If you only have five minutes, do those and reject the posts you'd never use, so I learn what you like.

## Funnel (from /api/growth/status)

| | Now | Last report (12-16) |
|---|---|---|
| Outreach emails sent, total | 175 | 150 |
| Free checks, total | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Signups, 7 days | 1 | not noted |
| Paying or trialing | 1 | 1 |

Signups count every user row, test accounts included, so the 1 in the last 7 days may be a test account. `email_blockers` is empty.

## Anything you need to do

1. **Test inbox placement. Still the top item.** Queue one outreach style email from the app to a Gmail and an Outlook address you own and see if it lands in the inbox, promotions or spam. Also check the reply inbox and the sending dashboard for bounces or complaints. Write what you find in BACKLOG.md and I'll act on it.
2. **Resend or reject email 122.**
3. **Do the free listing notes** (171, 199, 227, 134) and approve or reject some of the 25 drafts.
4. Still yours (landing site or sign-in code I can't touch), all in BACKLOG.md:
   - New from QA last night: landing card "01 · Visibility" says Ravenmark asks "the AI assistants your customers use", but the landing FAQ and the app say it asks one ChatGPT-family model. For a product sold on accuracy, the card should match
   - The landing site's step 01 and FAQ still say the free check needs a city
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

13 small fixes, every deploy healthy.
- **The free check reads what people type better.** It repairs a mistyped https:// ("https//joesac.com"), drops punctuation typed around the website or after the city ("Denver."), treats "Online!" or "Nationwide," as no city, and tries www. when the bare site name doesn't answer.
- **The free check report is more accurate.** An FAQ heading low on a long homepage is now found, so the report no longer tells an owner to add an FAQ they already have.
- **Fewer false alarms from the fact check.** It now reads hours written the short way ("8-5pm", "Mon-Fri 8-5"), "noon" and "midnight", "$2 million" and spelled-out numbers like "two hundred" the way people mean them. A made-up "$2 million" is now caught instead of read as $2.
- **Safer emails.** A sign-off blank like "[CONFIRM: owner's first name]" no longer gets filled with the reader's name, and addresses copied with "mailto:" in front are cleaned so they send and still hit the already contacted and unsubscribed checks.

## Next three things I'll do

1. OUTREACH keeps to the 25 a day cap with the short email and new trades and towns. No more volume while delivery is unknown.
2. LISTINGS drafts DevHunt next, then more free directories, since that path doesn't depend on email.
3. BUILD keeps to the free check path first, then sending, then the fact check. QA runs tonight and rechecks the 5 open landing and sign-in items.
