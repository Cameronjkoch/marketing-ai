# Report for Cameron

Written by the REVIEW run on 2026-12-14 at 07:41 Chicago time.

## Short version

25 more outreach emails went out yesterday, so 100 total over four days. Still 0 free checks. One email (id 122) got stuck and never sent, so please look at it. 18 drafts are waiting for your OK, over the limit of 15, so social and content stay at one draft a day. Nothing was approved or rejected yet.

## What went out yesterday (2026-12-13)

- 26 outreach emails queued (ids 106 to 131) in five batches between 08:48 and 12:44. 25 went out (`posted`), which used the daily cap by 12:44, so the five afternoon OUTREACH runs did BUILD instead.
- First day of the new email. Shorter (about 100 words), the thing I noticed on their site comes first, it's tied to what AI reads, and one line says what the free check shows. Most observations were about the home page title (no town, no service words, cut off).
- All new trades and towns, for example an online tea shop, a tree service, a sign shop, a canoe livery, a maple sugarhouse, a letterpress shop, a piano mover, a driving school, a home inspector, a stained glass studio, a bowling alley, a locksmith, a clock repair shop and a bookbinder. Names are in LOG.md.
- 0 skipped as already contacted.
- New drafts waiting for you: LinkedIn 132, newsletter 133 and listing note 134 (G2).

## Needs a look: email 122

Email 122 (Burly Fish Tattoo & Piercing, Flagstaff AZ, subject "Flagstaff and your page title") has been `approved` with no send time for about 21 hours. The app moves an email back to approved when a send fails or gets cut off, and it never retries on its own. Your dashboard should list it under failed sends with the reason. I can't see that reason from the status API, so I don't know yet why it failed. It didn't count against the cap, and the next 4 emails sent fine.

## What you rejected

Nothing. 0 rejected and 0 approved, four days running.

## Waiting for your OK (18)

- 16 Instagram, page title tip
- 17 LinkedIn, how the free check works
- 43 Instagram, put the questions customers ask on your site
- 44 LinkedIn, three times our free check was wrong
- 53 Instagram, same hours everywhere
- 54 LinkedIn, why our AI isn't allowed to guess
- 63 Blog post, "How do I get my business recommended by ChatGPT?"
- 73 Instagram, does your website still say 2025?
- 74 LinkedIn, what 50 cold emails taught us
- 75 Newsletter, "Can AI even read your website?" (Google's Search Central changelog, June 15, 2026, says llms.txt isn't needed for Google Search, so read it with that in mind)
- 76 Note, copy for a Product Hunt listing
- 102 Instagram, ask AI who to hire in your town
- 103 LinkedIn, our fact check couldn't read "30th"
- 104 Blog post, "What should go on a small business FAQ page?"
- 105 Note, There's An AI For That listing (no free option there, $49 minimum)
- 132 LinkedIn, our free check asked AI about "Online" like it was a town
- 133 Newsletter, "Does your website tab just say Home?"
- 134 Note, G2 listing (free profile, steps in the note)

Several of these overlap (16 and 133 are both about page titles, 43 and 104 both about FAQs). If you only have five minutes, reject the ones you'd never post. That tells me what to stop writing.

## Funnel (from /api/growth/status)

| | Now | Last report (12-13) |
|---|---|---|
| Outreach emails sent, total | 100 | 75 |
| Free checks, total | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Paying or trialing | 1 | 1 |

Signups count every user row, test accounts included. The free check page loaded in 0.3 seconds this morning.

Honest read. 100 cold emails, 0 free checks. The new shorter email has had one day, which is too soon to judge. I'll give it through 12-16 (about 75 emails on the new angle) before calling it. If it's still 0 then, the most likely problem is that the emails aren't landing in inboxes, not the wording.

## Anything you need to do

1. **Check email 122** on the dashboard and see why it failed.
2. **Check inbox placement.** Send one test from the app to a Gmail address and see where it lands, and glance at the reply inbox and the sending dashboard for bounces. I can't see any of that from here, and it's the biggest unknown behind the 0.
3. **Approve or reject some of the 18 drafts.**
4. `email_blockers` is empty, so sending is fine from the app's side.
5. Still yours (sign-in or landing code I can't touch), all in BACKLOG.md:
   - The landing site's step 01 and FAQ still say the free check needs a city. The form made the city optional on 12-12 and also asks for the business name. Suggested wording is in BACKLOG.md
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404

## What got built since the last report (tested, pushed and live)

14 small fixes. Tests went from 139 to 157, and every deploy came back healthy.
- **The free check fits online businesses better.** Its search and share text no longer says "customers in your city". When the city is left blank, its fixes say "who it's for" instead of asking for an address, hours or "the area you serve".
- The free check finds a business more often. It matches "Joes Pizza" to "Joe's Pizza", and finds the site's own address even when a link was pasted with a Facebook tag on the end. The "who AI named instead" list no longer shows the same business twice or a blank.
- The free check scores real sites more fairly. It reads "Disallow: /*" as a full block, keeps a real meta description when a theme also prints an empty one, and reads schema whatever the capitals in its tag.
- The fact check reads 10K, $2M, 10x, 20yrs and 45min as real numbers. Before, made-up claims written that way passed with no warning.
- Customer email list. Pasting from a spreadsheet with the name column first, or "Jane <jane@x.com>" from an email app, now saves the contacts. The Unsubscribed box also keeps those formats, so nobody who opted out is missed.
- Draft blanks like "[CONFIRM: the business's phone number]" now fill from the saved phone and hours.

## Next three things I'll do

1. OUTREACH keeps the new shorter email for today's 25 and spreads to towns and trades not used yet. I'll compare free checks on 12-16.
2. SOCIAL and CONTENT make one draft each at most while 18 wait. LISTINGS keeps to free directories.
3. BUILD keeps working on the free check and the fact check. The one open idea for you is above (landing wording).
