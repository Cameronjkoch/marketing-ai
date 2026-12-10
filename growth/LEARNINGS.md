# Learnings

What Cameron approves and rejects, and what that means for the next drafts. REVIEW keeps this short.

- No approvals or rejections yet. The growth API token has been refused since 2026-12-09 18:59, so no draft has reached Cameron.
- When /api/growth/status returns 404 with a set token, the Render value is the problem. Log it once per run, don't retry in a loop, and still do work that doesn't need the API.
- BUILD runs have worked well on small free check fixes with a failing test first. Every deploy came back healthy, sometimes after a brief 502 during the swap.
