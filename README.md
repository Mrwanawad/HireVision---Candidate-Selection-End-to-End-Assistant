# HireVision

Score a CV against a job and see the exact CV lines behind every score.

HireVision reads a CV (PDF, DOCX, TXT or an image), compares it with the role you describe, and returns a
structured screening report from an LLM (Groq, Mistral or a local Ollama model). Every score cites lines
copied from the CV, and each quote is checked against the CV text before you see it. Text hidden in a CV
to fool the model is stripped and flagged.

**Live demo:** [hirevision.streamlit.app](https://hirevision.streamlit.app) · sample CVs built in · uploads are never stored

[![CI](https://github.com/Mrwanawad/HireVision---Candidate-Selection-End-to-End-Assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/Mrwanawad/HireVision---Candidate-Selection-End-to-End-Assistant/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## Quick start

You need Python 3.12 and one provider key (a free [Groq key](https://console.groq.com/keys) is enough),
or [Ollama](https://ollama.com) running locally.

```bash
git clone https://github.com/Mrwanawad/HireVision---Candidate-Selection-End-to-End-Assistant.git HireVision
cd HireVision
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
# put your key in .env: GROQ_API_KEY=...   (or LLM_PROVIDER=ollama)
```

Run the UI:

```bash
streamlit run src/streamlit-app/app.py          # http://localhost:8501
```

Run the API:

```bash
uvicorn main:app --app-dir src --reload         # http://localhost:8000/docs
```

Or everything in Docker (API, UI and Postgres for saved results):

```bash
docker compose up --build                       # UI :8501, API :8000
```

## Using the API

```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -F "file=@src/assets/samples/cv1_backend_laravel.pdf" \
  -F 'user_entries={"seniority":"Senior","years_of_exp":5,"job_role":"Backend Engineer","required_skills":["Python","FastAPI","PostgreSQL"],"job_description":"Build and run backend APIs."}'
```

| Endpoint | What it does |
| --- | --- |
| `POST /api/v1/analyze` | One CV (multipart `file` + `user_entries` JSON in the body) → report, evidence, flags, latency, tokens, cost |
| `POST /api/v1/analyze/batch` | Up to 20 CVs (`files`) for one job, scored 3 at a time, ranked best first |
| `GET /api/v1/analyses`, `GET /api/v1/analyses/{id}` | Saved results, when `DATABASE_URL` is set |
| `GET /health` | Liveness check used by Docker |

Errors are plain HTTP: 400 bad input, 413 too large, 415 unsupported type, 429 rate limited (with
`Retry-After`), 502 unusable model output, 503 no provider available.

A response looks like this (trimmed):

```json
{
  "report": {
    "screening_verdict": "Standard",
    "full_evaluation": {
      "final_fit_score": 72,
      "hiring_recommendation": "Hire",
      "score_evidence": ["Built the usage ingestion API in FastAPI, processing 40M events/day into PostgreSQL"]
    },
    "stack_compatibility": {"overall_compatibility_score": 80, "breakdown": [{"required_skill": "FastAPI", "candidate_status": "Matched", "evidence": "..."}]}
  },
  "evidence": [{"text": "Built the usage ingestion API in FastAPI, ...", "supports": "final_fit_score", "verified": true}],
  "evidence_verified_ratio": 1.0,
  "injection_flags": [],
  "provider": "groq", "model": "meta-llama/llama-4-scout-17b-16e-instruct",
  "latency_ms": 2140, "usage": {"input_tokens": 4120, "output_tokens": 980, "cost_usd": 0.00079},
  "warnings": []
}
```

## How it works

```mermaid
flowchart LR
    UI[Streamlit UI] --> CORE
    API[FastAPI /api/v1] --> CORE
    subgraph CORE[services.analyzer]
        direction TB
        V[Validate file<br/>type, size] --> X[Extract visible text<br/>PDF · DOCX · TXT · image]
        X --> G[Guard<br/>drop hidden text,<br/>flag instructions]
        G --> P[Prompt<br/>CV wrapped as data]
        P --> R[Rate limit · timeout ·<br/>retry 429/5xx · fallback]
        R --> J[Validate JSON report]
        J --> E[Check every quote<br/>against the CV]
    end
    R --> L1[Groq]
    R --> L2[Mistral]
    R --> L3[Ollama]
    E --> DB[(Postgres<br/>optional)]
    E --> LOG[JSON logs<br/>latency · tokens · cost]
```

- **One core, two front ends.** The API and the UI both call `services.analyzer`. Neither imports the other's framework.
- **One provider contract.** Groq, Mistral and Ollama each implement `complete(Prompt) -> LLMReply`, use JSON
  mode at temperature 0 with a fixed seed, and their output is validated into the same `AnalysisResult`.
- **Resilience.** Each attempt has a timeout (`LLM_TIMEOUT_S`); only timeouts, dropped connections, 429 and
  5xx are retried, with backoff (`LLM_MAX_RETRIES`); then the next provider in `LLM_FALLBACKS` is tried.
- **Evidence.** The model must copy 2-5 CV lines behind the final score and one per matched skill. Each
  quote is matched against the CV text (case, spacing and punctuation tolerant; numbers must match exactly).
  Unfound quotes are marked and raise a warning.
- **Prompt injection.** White, microscopic or off-page text in PDFs and hidden runs in DOCX are removed
  before the model sees the CV, and reported. Visible lines addressed to the evaluator are flagged, and the
  prompt treats the whole CV as data.
- **Batches.** Up to `BATCH_MAX_FILES` CVs, `BATCH_CONCURRENCY` at a time. There is no queue or cache: the
  provider's rate limit, not this server, is the bottleneck, so a worker would only add moving parts, and
  caching an LLM judgement would hide how stable it is.
- **Storage.** Off unless `DATABASE_URL` is set. Stores the CV's SHA-256, the criteria and the report, never
  the file. The public demo runs with `DEMO_MODE=true`, which never stores anything.

## Does the scoring work?

Measured on 10 synthetic CVs × 3 real public job posts (Pump.co backend, Point72 ML, StockX frontend).
Ground truth is a human's 1-5 label for each pair, given blind to the app's scores; no model wrote labels.
Full method, raw runs and per-pair tables: [eval/RESULTS.md](eval/RESULTS.md).

<!-- EVAL:START -->
Results are being collected; see [eval/RESULTS.md](eval/RESULTS.md).
<!-- EVAL:END -->

Reproduce:

```bash
python eval/build.py                    # render CVs and variants to PDF
streamlit run eval/label_app.py         # label pairs blind (1-5), writes eval/labels.csv
python eval/run.py --suite all          # agreement, stability, bias, injection
python eval/report.py                   # writes eval/RESULTS.md
```

## Configuration

All settings come from `.env` (see `.env.example`). Only the key for the provider you use is required.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `groq` | `groq`, `mistral` or `ollama` |
| `GROQ_API_KEY`, `GROQ_MODEL` | – , `meta-llama/llama-4-scout-17b-16e-instruct` | Groq |
| `MISTRAL_API_KEY`, `MISTRAL_MODEL` | – , `mistral-small-latest` | Mistral |
| `OLLAMA_MODEL`, `OLLAMA_HOST` | `gemma3`, `http://localhost:11434` | Local models |
| `LLM_FALLBACKS` | `[]` | e.g. `["mistral","ollama"]` |
| `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES` | `60`, `2` | Per attempt |
| `RATE_LIMIT_PER_MINUTE`, `DAILY_ANALYSIS_LIMIT` | `10`, `0` (off) | Per caller IP / global |
| `FILE_MAX_SIZE`, `IMAGE_MAX_SIZE` | `10`, `10` | MB |
| `BATCH_MAX_FILES`, `BATCH_CONCURRENCY` | `20`, `3` | Batch endpoint and UI |
| `DATABASE_URL` | empty (off) | e.g. `postgresql+psycopg://user:pass@host:5432/db` |
| `DEMO_MODE` | `false` | No storage, max 5 CVs per run |
| `LLM_PRICES` | Groq/Mistral list prices | USD per 1M tokens, for cost logs |

## Development

```bash
pip install -r requirements-dev.txt
pytest -q                 # no network, no keys needed
ruff check src tests eval
```

CI runs lint, the tests (with a real Postgres service), and builds the Docker image and checks it answers
`/health`. Hosting options for an always-on demo are compared in [docs/hosting.md](docs/hosting.md).

## Project layout

```text
src/
  main.py                 FastAPI app, error mapping, /health
  routes/                 /api/v1 endpoints
  services/               analyzer (the core), resilience, ratelimit, guard, storage, logs
  controllers/            file validation and text/image extraction
  stores/providers/       Groq, Mistral, Ollama behind one interface
  schemas/                system prompt and prompt builder
  models/                 request, report and result schemas
  streamlit-app/          recruiter UI
  assets/samples/         synthetic sample CVs and sample jobs
eval/                     dataset, labelling tool, runner, report
tests/                    pytest suite (fakes for every provider)
```

## License

MIT. See [LICENSE](LICENSE).
