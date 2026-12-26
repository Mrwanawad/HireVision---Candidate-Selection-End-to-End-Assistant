# Hosting the public demo

The current demo at hirevision.streamlit.app sleeps after 12 hours without visitors, so a recruiter
opening it from a CV often lands on the "This app has gone to sleep" page and has to wake it.

Checked on 2026-12-26 against each provider's own docs:

| Option | Stays awake? | Cost for this app | Notes |
| --- | --- | --- | --- |
| Streamlit Community Cloud (current) | No: sleeps after 12 h idle, wake needs a click | Free | [forum, Mar 2025](https://discuss.streamlit.io/t/web-apps-keeps-on-sleeping-after-30-minutes-or-a-day-of-inactivity/97350). Keep-alive bots are a workaround, not a guarantee. |
| Render free web service | No: spins down after 15 min idle, ~1 min cold start | Free; always-on Starter is paid | [render.com/docs/free](https://render.com/docs/free) |
| Koyeb free instance | No: scales to zero after 1 h idle | Free; eco-micro 512 MB always-on ~$2.68/mo | [koyeb.com/docs/run-and-scale/scale-to-zero](https://www.koyeb.com/docs/run-and-scale/scale-to-zero) |
| Hugging Face Spaces | Sleeps after 48 h idle on free CPU | Docker Spaces now need PRO ($9/mo) to create | [HF docs](https://huggingface.co/docs/hub/en/spaces-overview) |
| **Fly.io, 1 × shared-cpu-1x 512 MB, always on** | **Yes** | **~$3.69-4/mo list price** (Ashburn price; Frankfurt is similar); Fly's Free plan includes $5 of usage a month once a card is added | [docs.fly.io/about/pricing](https://docs.fly.io/about/pricing), [fly.io/learn/paas-pricing-compared](https://fly.io/learn/paas-pricing-compared/) |

## Recommendation: Fly.io, one always-on 512 MB machine

- It is the only option here that never sleeps for under $5 a month, and the listed price fits inside
  Fly's monthly usage allowance, so the expected bill is $0-$4.
- It runs the same Docker image as CI, so what passes CI is what recruiters see.
- `fly.toml` is ready: Streamlit UI on port 8080, `DEMO_MODE=true`, no database, health check on
  `/_stcore/health`, `auto_stop_machines = "off"`, `min_machines_running = 1`.

The demo's own safeguards, all set in `fly.toml`:

- `DEMO_MODE=true`: results are never written anywhere; uploads stay in memory for the request only.
- `RATE_LIMIT_PER_MINUTE=6` per visitor IP and `DAILY_ANALYSIS_LIMIT=300` across everyone, so a
  scraper cannot burn the Groq quota. At ~$0.0007 per analysis on Groq's list price, the daily cap
  bounds LLM spend at well under $1 a day.
- Max 5 CVs per run in demo mode; 10 MB per file.

## Deploying (needs an owner decision: a card on Fly and the Groq key)

```bash
fly auth login
fly launch --no-deploy --copy-config --name hirevision-demo
fly secrets set GROQ_API_KEY=...
fly deploy
```

Then point the README's live-demo link at `https://hirevision-demo.fly.dev` (or a custom domain).
Keep the Streamlit Cloud app as a backup; it deploys from `main` with the same entry point. If it stays the public demo, add `DEMO_MODE = "true"` and `DAILY_ANALYSIS_LIMIT = "300"` to its secrets: both default off.

Measured: the image serving the UI idles at ~50 MB and peaks ~130 MB while preparing all six sample CVs, so 512 MB is enough.
