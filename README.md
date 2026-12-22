# Society of Researchers

A multi-agent research orchestration system that takes research through framing, evidence and findings, each worked on by a panel of AI agents with deliberately conflicting perspectives, and then writes it up. A conflict-detection pass surfaces where the agents agree, disagree, and contradict themselves — and a human researcher reviews, edits, and approves at every checkpoint before advancing.

> 🔗 Live demo: **[societyofresearchers.com](https://societyofresearchers.com/)**

![Projects list](docs/screenshots/01-projects-list.png)

## What it is

Most AI research tools collapse multiple model runs into a single answer. This one keeps the disagreement visible. For every stage of a research project, a panel of 4–8 agents analyzes the same question from incompatible angles, a separate pass extracts their agreements and tensions, and the human picks what to ship. The result is a piece of work where the reasoning is auditable and the human stays in control of the synthesis.

With earlier models, a stage took ~2–4 minutes on demo settings and ~5–10 on quality settings. Findings takes longer than the other stages, because its critics wait for the other agents.

## Architecture

```
┌──────────────┐    HTTPS     ┌────────────────┐  Anthropic API
│  Vercel      │ ───────────▶ │  Fly.io        │ ───────────────▶  Claude
│  (Next.js)   │   /api/*     │  (FastAPI +    │
│              │  CORS direct │   SQLite vol)  │
└──────────────┘              └────────────────┘
```

- **Backend** — Python 3.13, FastAPI, SQLite on a Fly persistent volume, async Anthropic client. SSE streaming for live agent progress, with a 10-second keepalive ping during long conflict-detection calls.
- **Frontend** — Next.js 16 (App Router), React 19, TypeScript, Tailwind v4, [shadcn/ui](https://ui.shadcn.com/) primitives. Calls the Fly backend directly via `NEXT_PUBLIC_API_URL` (no Vercel proxy — eliminates serverless-timeout failure modes on long stage runs).
- **Deployment** — Vercel auto-deploys frontend on every push to `main`; a GitHub Actions workflow tests the backend and deploys it to Fly when `backend/` changes on `main`. Custom domain `societyofresearchers.com` (apex + www) routes to Vercel.

## The four steps

| Step | Name | What happens | You approve it? |
|---:|------|--------------|---|
| 1 | Framing | The Scoper, The Expander, The Stakeholder Mapper and The Assumption Breaker question the question | Yes |
| 2 | Evidence | The Archivist, The Fieldworker, The Quantifier, The Skeptic and The Outlier Hunter gather and weigh what is known | Yes |
| 3 | Findings | The Coder, The Theorist, The Connector and The Pattern Breaker interpret the evidence. **Then** The Contrarian, The Verifier, The Confidence Rater and The Specificity Enforcer read those interpretations and test them | Yes |
| 4 | Outputs | A report, executive brief, decision list or set of concepts, written when you ask | No |

In each of the first three, the agents run in parallel (up to a configurable concurrency cap). A separate "conflict detector" call then compares their outputs and extracts agreements, disagreements, internal contradictions, and a synthesis paragraph.

Agents that run in parallel can't see each other's work, so an agent whose job is to criticize the others has to run after them. Those agents are marked **Critic**. You can make any agent a critic, in any stage, from the Agents page.

### Six-stage projects

Projects used to have six stages, each approved: Problem Framing, Evidence Gathering, Analysis & Interpretation, Insight Synthesis, Communication, and Prototype & Intervention. Existing projects keep them and work as before. The API still creates six-stage projects unless the request says `"steps": 4`, which the web app does. The iOS app only knows six stages: projects made there work, but four-step projects show up wrong in it.

## How it works

### 1. Create a project

You start with a research question. Optional: add background context and a folder to group related projects. You add documents in Stage 2.

![New project form](docs/screenshots/05-new-project.png)

### 2. Run a stage and watch agents complete in parallel

The overview lists every step, with the status and synthesis of each stage. Inside a project, a slim stepper up top shows which stages are approved, running, or ready to review, and takes you to any of them.

_(The screenshots below predate the current stage page.)_

![Project overview](docs/screenshots/02-project-overview.png)

When you click **Run Stage**, agents start in waves (capped at 2 concurrent on the demo tier to stay under Anthropic's connection limit) and their outputs appear as each one completes. The run belongs to the server: you can close the tab or reload, and the page rejoins the run when you come back.

![Stage detail](docs/screenshots/03-stage-detail.png)

### 3. Give step 2 real evidence

Step 2 (Evidence) works from two things:

- **Your documents.** PDF, Word (`.docx`), text or CSV. Every agent reads them in full, in every stage you run after adding them. The limit is 400,000 characters per project. Haiku 5.5 costs five times more per token on prompts over 100,000 tokens, which takes roughly 300,000 characters.
- **Web search.** On by default, with a switch per project. Agents write their own queries from your question, context and documents, so turn it off for confidential work. Only step 2 searches; later stages work from the evidence you approved.

Claims that cite a document or web page carry a tag like **S3**. Click it to see the passage. Tags come from the citations the Claude API attaches to its response, not from the model's say-so, and they keep the same number in later stages and in the report. If a model writes a tag that doesn't exist, it is replaced with "[unknown source]". A claim with no tag has no source.

A tag proves the agent was shown that passage. It doesn't prove the passage supports the claim, or that the source is any good. In later stages, it is the model that decides which tags to carry forward.

### 4. Review the debate

After all agents finish, the **conflict detector** pass extracts where they agree, where they disagree (with each agent's position and what it's based on), what tensions remain unresolved, which claims have no source, which agents contradict themselves, and a synthesis paragraph. If the analysis fails or is cut off, the page says so. The stage page puts it all in one place: the synthesis first, then disagreements, then anything you should check before relying on it. Agreements and the agents' full outputs are folded away at the bottom.

The disagreement is where the value is — most "give me an answer" AI tools paper over the disagreements; this one foregrounds them. There is no quota, though: if the agents broadly agree, the page says so. Treat that agreement with some suspicion, because the agents share a model.

### 5. Edit, override, or accept

**Edit or add a note** on the synthesis lets you rewrite it or leave guidance for later stages. Your version *replaces* the agents' outputs and synthesis in later stages and in the final report, and your notes go with it. (The report still lists where the agents disagreed, as a debate record.) Overrides survive a re-run, and approving a stage saves any unsaved text first.

### 6. Approve and advance

Approving a stage locks its output and passes it as context to the next stage's agents. Once you approve Findings, go to Outputs and make what you need:

- **Report**: the full write-up
- **Executive brief**: one page, including what the reader may not want to hear
- **Decisions**: the choices the findings force, with options and the cost of being wrong
- **Concepts**: rough ideas, which two critics then read. Could it be built, and would people want it?

Each one is saved and only rewritten when you ask. The page tells you if stages have changed since.

### Agent management

Toggle agents on/off per project, edit their system prompts, change stage assignment, make them critics, or create entirely new ones.

![Agents page](docs/screenshots/04-agents.png)

## Quick start (local dev)

```bash
# 1. Backend
cd backend
cp .env.example .env
# edit .env and add your ANTHROPIC_API_KEY
uv sync
uv run uvicorn sor.main:app --reload --port 8000 --app-dir src

# 2. Frontend (in another terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:3000

Backend tests (no API key needed): `cd backend && uv sync --extra dev && uv run pytest`

The Next.js dev server proxies `/api/*` to `http://localhost:8000` automatically when `NEXT_PUBLIC_API_URL` is unset, so no extra config is needed for local dev.

## Configuration

Backend reads these from `backend/.env` (or env vars on the deployed host):

| Variable | Default | What it does |
|----------|---------|--------------|
| `ANTHROPIC_API_KEY` | _(required)_ | Anthropic API key |
| `DEFAULT_MODEL` | `claude-sonnet-5-6` | Model for conflict detection + report generation (full quality) |
| `AGENT_MODEL` | _(unset)_ | If set, overrides the per-agent stored model. Use `claude-haiku-5-5` for fast, cheap demos |
| `AGENT_MAX_TOKENS` | `5500` | Cap on answer length per agent run. Critics get twice as much. Room for the model's thinking is added on top |
| `AGENT_MAX_CONCURRENCY` | `3` | How many agent calls hit Anthropic at once. Lower this if you hit `429: concurrent connections` errors |
| `WEB_SEARCH_MAX_USES` | `5` | Most web searches one step 2 agent may run. Anthropic charges $10 per 1,000 searches, plus tokens for the results |
| `APP_PASSWORD` | _(unset)_ | Shared password. With it set, people without it can only read projects you publish (the switch on a project's page). Unset means **no login**: anyone with the URL can read, delete, and spend your credits. The iOS app can't send a password yet, so it is read-only too |
| `SHUTDOWN_GRACE_SECONDS` | `5` | How long in-flight stage runs get to finish when the server stops |
| `DATABASE_PATH` | `./data/sor.db` | SQLite path |

Demo-mode preset (for the live Fly app):

```bash
AGENT_MODEL=claude-haiku-5-5
AGENT_MAX_CONCURRENCY=2
```

To dial back up to quality mode: `flyctl secrets unset AGENT_MODEL AGENT_MAX_TOKENS AGENT_MAX_CONCURRENCY --app sor-backend`.

## Deployment

### Backend → Fly.io

```bash
cd backend
flyctl launch  # first time only — uses the bundled fly.toml
flyctl deploy --remote-only
```

After that, `.github/workflows/deploy-backend.yml` deploys it for you. It needs a repository secret named `FLY_API_TOKEN`, holding a deploy token for the app.

Notes:
- The machine sleeps when idle (`min_machines_running = 0`). `kill_timeout` and `SHUTDOWN_GRACE_SECONDS` in `fly.toml` give an in-flight run up to ~5 minutes to finish and save before a stop or deploy. Runs still going after that are lost.
- To require a login: `flyctl secrets set APP_PASSWORD=...`. Use a long one; there is no rate limiting on guesses.
- `ANTHROPIC_API_KEY` must be set as a Fly secret: `flyctl secrets set ANTHROPIC_API_KEY=sk-ant-...`
- A 1 GB volume is mounted at `/data` for the SQLite DB.

### Frontend → Vercel

GitHub auto-deploy is wired — pushing to `main` triggers a production build. The project is configured with `rootDirectory: frontend` in Vercel.

`NEXT_PUBLIC_API_URL` must be set in Vercel env vars (Production + Preview + Development) to your Fly backend URL — e.g. `https://sor-backend.fly.dev`. This makes the browser call the backend directly via CORS, avoiding Vercel's serverless function timeout for long-running SSE streams.

## Reliability notes

A few things that took fighting with to get the pipeline reliable:

- **SSE keepalive** — `EventSourceResponse(ping=10)` so intermediate proxies don't kill the stream during the silent 70–120s conflict-detection LLM call.
- **Anthropic concurrency cap** — Anthropic enforces a per-tier "concurrent connections" limit separate from RPM/TPM. With 8 agents running `asyncio.gather`, that cap trips immediately on lower tiers. The orchestrator now uses an `asyncio.Semaphore` with `AGENT_MAX_CONCURRENCY=2` for the demo tier.
- **Jittered retries with `Retry-After`** — the LLM client honors Anthropic's `retry-after` header on 429s and falls back to jittered exponential backoff. Without jitter, all retrying agents collide on the same wakeup tick and re-trip the limit.
- **Runs outlive connections** — each stage run is a server-side task that records its events. If the SSE stream drops, the client rejoins with `?attach=true` and the server replays the run from the start. If the run ended in the meantime, the client loads the saved result.
- **No silent truncation** — the debate analysis and report fail loudly if they hit their token limit, instead of being repaired into something plausible but incomplete.
- **Direct frontend → backend** — `NEXT_PUBLIC_API_URL` points the browser straight at Fly. Going through a Vercel rewrite would have exposed the SSE stream to Vercel's serverless function timeout (30s), which kills any non-trivial stage run.

## Project structure

```
society-of-researchers/
├── backend/
│   ├── src/sor/
│   │   ├── config.py            # Settings (env-driven)
│   │   ├── main.py              # FastAPI app + lifespan
│   │   ├── engine/
│   │   │   ├── orchestrator.py  # Stage runner, semaphore, SSE events
│   │   │   ├── runs.py          # Background runs that clients can leave and rejoin
│   │   │   ├── sources.py       # Source tags, built from API citations
│   │   │   ├── documents.py     # Text from PDF, Word and text files
│   │   │   ├── context.py       # How overrides replace AI text downstream
│   │   │   ├── llm_client.py    # Async Anthropic client w/ retries + jitter
│   │   │   ├── conflict_detector.py
│   │   │   ├── defaults.py      # Default agents
│   │   │   ├── findings.py      # The Findings panel for four-step projects, critics included
│   │   │   └── outputs.py       # Report, brief, decisions and concepts
│   │   ├── routes/              # /projects, /stages, /agents, /documents
│   │   └── store/               # SQLite via aiosqlite
│   ├── fly.toml
│   └── pyproject.toml
└── frontend/
    └── src/
        ├── app/                 # Next.js App Router pages
        ├── components/ui/       # shadcn/ui primitives + custom layout
        ├── components/agents/   # Agent management UI
        ├── components/stage/    # Stage view (synthesis, disagreements, agent outputs)
        ├── components/project/  # Stage stepper
        └── lib/
            ├── api.ts           # Typed API client
            ├── sse.ts           # SSE handler with auto-recovery
            └── types.ts         # Project/AgentConfig/StageResult types
```
