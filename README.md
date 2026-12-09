# Ravenmark

An AI marketing team (Ravenmark) for local business clients. It takes the parts of
Okara and Ryze that work and drops the parts that don't.

| Kept from | Feature |
|---|---|
| Okara | Paste a website and get context docs written: product info, competitors, strategy, 30-day calendar |
| Okara | GEO score with a full breakdown, tracked AI questions, and history |
| Okara | Teach it how the client writes from real samples |
| Ryze | Google search ad and Meta ad copy to test, with character limits checked |

**What's different: it doesn't guess.** Tools like these tend to state assumptions as facts,
which can get a business in trouble. Here:

- **Facts need receipts.** During onboarding every fact must quote the client's site word for
  word. We check each quote against the pages we downloaded. Facts that can't be proven go
  on an "ask the client" list instead of into the copy.
- **Every draft is fact checked.** A free check flags any price, percent, or number that isn't
  in the client's facts. A second AI pass lists any claim it can't back up, plus risky
  wording like guarantees or "#1". Flags show in red in the dashboard.
- **The GEO score only counts what was measured.** We only report AI platforms we actually
  asked (a ChatGPT model on Azure, with live web search). Claude, Perplexity, Gemini and Copilot show as
  "not measured" instead of a made-up number. Each point in the score says where it came from.
- **Three agents, not nine.** Visibility (SEO + GEO), Content (email, Instagram, LinkedIn,
  toggled per client), and Ads.
- **Cost shown per run**, so you know what each client costs to serve.
- **Multi-client** from day one, since Ravenmark serves many clients.

Nothing is published automatically. Every draft waits for a person to approve it.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env      # then paste your Azure AI endpoint and key into .env
```

## Use

```bash
python serve.py            # dashboard at http://127.0.0.1:5000
python serve.py --mock     # same, with fake output and no cost, for demos and testing
```

From the dashboard: **+ New client** to onboard from a URL, then the client's **Overview** to
run agents, see the GEO score, read the context docs, and teach the voice. Review everything
under **Drafts**.

Command line also works:

```bash
python -m marketing_ai.run --onboard https://theirsite.com --city "Fort Worth, TX"
python -m marketing_ai.run --client demo-hvac
python -m marketing_ai.run --all --agents content ads
```

## Client folders

```
clients/<slug>/
  profile.yaml     facts, goals, channels, rules (sources + needs_confirmation from onboarding)
  voice.md         learned writing voice
  docs/            product info, competitors, strategy, calendar, pages read
```

Copy `clients/_template` to set one up by hand. `clients/demo-hvac` is a made-up business for demos.

## Cost

Set `MARKETING_AI_MODEL` in `.env`. Opus is the default and most accurate. Sonnet or Haiku
cut cost a lot. The Visibility agent costs the most because of web searches. Check the
estimated cost column on each client's overview, and price retainers well above it.

## Hosting (Render)

The repo includes `render.yaml`, so Render can set everything up from it.

1. Push this repo to a **private** GitHub repo.
2. In Render: **New > Blueprint**, pick the repo. It reads `render.yaml`.
3. Fill in the values it asks for:
   - `APP_PASSWORD`, 12+ characters, which is the login
   - `ANTHROPIC_API_KEY`
   - the SMTP details, if you have them
   
   `SECRET_KEY` is generated for you.
4. Deploy. Open the URL, sign in, and check that Home loads.

How the hosted version works:
- It runs one worker on purpose (see `wsgi.py`), so scheduled emails never send twice.
- Drafts, clients and contact lists live on the persistent disk at `/var/data`. The clients in this repo are copied there on the first boot only.
- It won't start without `APP_PASSWORD` and `SECRET_KEY`.
- Site check refuses private or internal addresses, so it can't be used to read the server's own secrets.
- Email stays in dry run (`EMAIL_DRY_RUN=1`) until you change it in Render's Environment tab.

## Not built yet

- Auto-posting. Needs each client's Meta and LinkedIn business accounts connected through
  their official APIs.
- Measuring ChatGPT, Perplexity, and Gemini directly. Needs API keys for each.
- Connecting to live ad accounts to audit spend (Ryze's main feature). Needs Google Ads API approval.
