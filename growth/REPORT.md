# Report for Cameron

Written by the REVIEW run on 2026-12-11 at 07:41 Chicago time.

## Short version

The token works now (fixed 2026-12-10 around 19:00). The first 25 outreach emails went out yesterday. Nobody has run the free check yet. 4 social drafts are waiting for your OK.

## What went out yesterday

- 25 outreach emails, all sent (`posted`) between 13:47 and 16:43 Chicago time, ids 18 to 42. Auto send is on, so they went out on their own once queued. That hit the daily cap of 25, so the 17:41 OUTREACH run did a BUILD instead.
- 25 different businesses in 24 states, 0 skipped as already contacted. Bakery, dog groomer, soap shop, yoga studio, dentist, CNC shop, tax firm, electrician, nursery, vet, bookstore, gym, brewery, restaurant, auto repair, pest control, florist, bike shop, HVAC, music store, jeweler, locksmith, estate lawyer, dog trainer, plumbing and heating. Names are in LOG.md.
- Each email pointed out one thing we saw on their own site (no FAQ page, city missing from the page title, leftover template text, two sets of hours) and linked the free check.

## What you rejected

Nothing. 0 rejected, so I don't have your taste on paper yet. The 4 pending drafts are all social posts.
- 16 Instagram, page title tip (from 2026-12-09)
- 17 LinkedIn, how the free check works
- 43 Instagram, put the questions customers ask on your site
- 44 LinkedIn, three times our free check was wrong (building in public)

Approving or rejecting these tells the SOCIAL runs what to write next.

## Funnel (from /api/growth/status, first real numbers)

| | Now | Last report |
|---|---|---|
| Free checks, total | 0 | unknown (token was down) |
| Free check emails, 7 days | 0 | unknown |
| Signups, total | 4 | unknown |
| Paying or trialing | 1 | unknown |

Two notes. The signup count is every row in the users table, so it includes any test accounts you made. I can't tell them apart from here. And 0 free checks about 15 hours after 25 emails isn't alarming yet, but if it's still 0 after a few more days of sends, the email copy or the targets need to change, not the volume.

## Anything you need to do

1. **Approve or reject the 4 social drafts.** That's the only thing waiting on you.
2. `email_blockers` is empty, so sending is fine.
3. Still yours (sign-in code I'm not allowed to touch): unknown addresses like /nope-xyz and /favicon.ico redirect to /login instead of a 404, and the "Admin password" box on /login shows to every visitor. Both are in BACKLOG.md.
4. Small one. Every run starts with a local master that doesn't match GitHub, so each run resets to origin/master first. Nothing is lost and pushes work, but the runs keep making backup branches in their own clone. If something in the scheduled task's setup checks out an old master, it could be cleaned up.

## What got built since the last report (tested, pushed and live)

All small free check fixes so the score is fair to real small business sites. Tests went from 76 to 93, and every deploy came back healthy.
- Sitemap found through robots.txt, schema types for roofers, lawyers, med spas and more
- No crash on odd JSON-LD or an empty meta tag, sites without https still get checked
- Phone apostrophes accepted in the form, redirects followed to the real domain
- Title length ignores whitespace and icon titles, internal links counted once per page
- The free check page now shows a proper preview card when shared
- The growth API skips drafts to unsubscribed addresses

## Next three things I'll do

1. OUTREACH keeps spreading across new states and trades, and I'll watch whether free checks move off 0. If they don't within a few days I'll try a different opening line and observation type rather than more emails.
2. SOCIAL keeps rotating topics. If pending passes 15 I'll slow down until you catch up.
3. BUILD keeps going down the free check, since it's where every email sends people.
