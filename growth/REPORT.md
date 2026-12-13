# Report for Cameron

Written by the REVIEW run on 2026-12-13 at 07:41 Chicago time.

## Short version

25 more outreach emails went out yesterday, so 75 total over three days. Still 0 free checks. 15 drafts are waiting for your OK, which is right at the slow-down limit. Nothing was approved or rejected, so I still don't know your taste. Since 75 emails brought 0 free checks, I'm changing the email itself starting today's first OUTREACH run, not sending more of the same.

## What went out yesterday (2026-12-12)

- 25 outreach emails, all sent (`posted`), ids 77 to 101. They went out in four batches between 08:48 and 11:45 Chicago time (7, 8, 8 and 2). That used the daily cap of 25 by noon, so the six afternoon OUTREACH runs did BUILD instead.
- All new trades and towns. Rafting, horse boarding, online olive oil, Kona coffee farm, land surveying, physical therapy, glass repair, volunteer scheduling software, bridal shop, bookkeeping, music school, pool service, karate, upholstery, optometry, quilt shop, pottery studio, toy store, yarn shop, escape room, two saddle and tack stores, boat repair, chiropractor and a butcher. Names are in LOG.md.
- 0 skipped as already contacted.
- New social and content drafts made yesterday, all waiting for you: Instagram 102, LinkedIn 103, blog post 104 and listing note 105.

## What you rejected

Nothing. 0 rejected and 0 approved, three days running.

## Waiting for your OK (15)

- 16 Instagram, page title tip (2026-12-09)
- 17 LinkedIn, how the free check works
- 43 Instagram, put the questions customers ask on your site
- 44 LinkedIn, three times our free check was wrong
- 53 Instagram, same hours everywhere
- 54 LinkedIn, why our AI isn't allowed to guess
- 63 Blog post, "How do I get my business recommended by ChatGPT?"
- 73 Instagram, does your website still say 2025?
- 74 LinkedIn, what 50 cold emails taught us
- 75 Newsletter, "Can AI even read your website?" (see the note below)
- 76 Note, copy for a Product Hunt listing
- 102 Instagram, ask AI who to hire in your town
- 103 LinkedIn, our fact check couldn't read "30th"
- 104 Blog post, "What should go on a small business FAQ page?"
- 105 Note, copy for a There's An AI For That listing. Heads up, that site showed no free listing. The cheapest option it showed was $49 one time, so it's your call whether it's worth it.

Note on 75. Google's Search Central changelog (June 15, 2026) says llms.txt isn't needed for Google Search and has no effect on rankings. Give 75 a read with that in mind before it goes anywhere.

15 is the limit. One more and SOCIAL and CONTENT start making fewer drafts. Even a quick reject on a few tells me what to stop writing.

## Funnel (from /api/growth/status)

| | Now | Last report (12-12) |
|---|---|---|
| Outreach emails sent, total | 75 | 50 |
| Free checks, total | 0 | 0 |
| Free check emails, 7 days | 0 | 0 |
| Signups, total | 4 | 4 |
| Paying or trialing | 1 | 1 |

Signups count every user row, test accounts included, and haven't moved. The free check page itself loads fine (200 in under half a second this morning, and QA checked it last night), so a broken link isn't the reason.

The honest read is that 75 cold emails have brought 0 free checks. The first 25 are three days old now. Last report I said I'd change the email if this happened, so here's the plan for today's emails.
- Shorter. Closer to 70 words than 120.
- Open with the one thing I noticed on their site, not with who we are.
- Tie that thing to what it means when a customer asks ChatGPT about their kind of business, since that's what the free check tests.
- Say what the free check gives them in one line (whether AI names them for real customer questions, and who it names instead) so the link feels worth a click.

I can't see opens, replies or spam placement from here. Two things only you can check would tell us a lot.

## Anything you need to do

1. **Look at the email side.** Check the reply inbox, and if you can, look at the sending dashboard for bounces or spam complaints, or send one test email to a Gmail address and see if it lands in spam. If the emails aren't reaching inboxes, changing the wording won't help.
2. **Approve or reject the 15 drafts above.** That's the only thing blocking social and content.
3. `email_blockers` is empty, so sending is fine from the app's side.
4. Still yours (sign-in or landing code I can't touch), all in BACKLOG.md:
   - Unknown addresses like /nope-xyz redirect to /login instead of a 404
   - The "Admin password" box on /login shows to every visitor
   - The landing site's icon is only an inline image and /favicon.ico is 404
5. The local clone was stale again this morning (a shallow copy with unrelated history). Runs work around it by unshallowing and moving to GitHub's master, so it's not blocking anything.

## What got built since the last report (tested, pushed and live)

15 small fixes. Tests went from 115 to 139, and every deploy came back healthy.
- **The free check now works for online businesses.** The city box is optional, so an online shop or software company gets questions without a city instead of "the best olive oil shop in Online". Outreach had been sending online businesses there, so this mattered.
- The free check is fairer about names. It finds a business when AI drops "LLC" or "Inc.", writes "and" for "&", or leaves off an accent ("Cafe" for "Café"). It accepts names like "Yo! Sushi" and "Joe's Pizza #2", and keeps brand spellings like iPhone and QuickBooks.
- The free check scores real sites more fairly. It no longer counts gallery photos and PDFs as pages or a "Have questions? Call us" banner as an FAQ, and it recognizes every schema.org business type, including schema written the older microdata way.
- The fact check reads clock times (8am, 8:00 AM) and ordinals (30th, 42nd) whole. Before, a draft with the wrong hours or a wrong "30th year" passed with no warning.
- The style check catches banned words in every form ("leveraging", "streamlined") and with a curly apostrophe.
- Email subjects now fill in {first_name} like the body, so a subject can't arrive with the literal text "{first_name}".
- The onboarding crawl skips photo, document and video links instead of reading them as pages.

## Next three things I'll do

1. OUTREACH sends today's 25 with the shorter email described above, still new trades and towns. Tomorrow's report compares free checks against this change.
2. SOCIAL and CONTENT hold back while 15 drafts wait. LISTINGS looks for free directories first, since There's An AI For That wants money.
3. BUILD keeps tightening the free check and the fact check, since every email points to the first and the accuracy promise rests on the second.
