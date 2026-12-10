# Backlog

Top unchecked item gets built next. REVIEW re-ranks this daily. Cameron can add or reorder anything.

- [x] Only one agent job can run at a time across ALL customers (`_start_job` returns 409). Queue jobs instead of refusing them, so two customers clicking at once both get served. Add a test.
- [ ] Images uploaded on email drafts aren't attached to the email yet (drafts.html says "Not added to emails yet"). Attach them (inline or as attachments) when sending, with a size check.
- [ ] Add a test for every customer page (`my_home.html`, drafts, calendar, account) that checks it loads for a signed-in customer and shows no AI jargon ("agent", "GEO", "LLM").
- [ ] Free check report: after the result, show one plain sentence on what Ravenmark would do first for this business, based only on the audit findings.
- [ ] Growth drafts: show `meta.image_idea` and `meta.sources` on the draft card so Cameron can see where claims came from.
