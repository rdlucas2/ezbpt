# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

ezbpt (Easy Boilerplate Templating) is a web app for generating boilerplate projects via [Copier](https://copier.readthedocs.io/) templates. A FastAPI backend runs Copier to generate projects and serves them as ZIP downloads. A Vue 3 frontend provides the UI for selecting templates, answering questions, and downloading/publishing generated projects to GitHub.

## Running the App

The primary way to run everything is Docker Compose:

```bash
docker compose up --build          # run with logs
docker compose down                # stop and remove containers
```

- Frontend: http://localhost:8080
- Backend API: http://localhost:8000

Ensure `frontend/.env` has `VITE_API_URL=http://localhost:8000`.

### Running services individually (no Docker)

**Backend** (from repo root):
```bash
cd backend && uvicorn main:app --reload --host 0.0.0.0 --port 8000
# or: make -C backend dev
```

**Frontend** (from repo root):
```bash
make -C frontend dev   # installs deps and runs vite dev server on :5173
```

### Linting / Formatting (backend only)

```bash
make -C backend lint   # ruff check
make -C backend fmt    # ruff check --fix + black
```

No test suite exists currently.

## Architecture

### Backend (`backend/`)

Single-file FastAPI app (`main.py`) — no sub-packages. Key pieces:

- **Template discovery**: Scans `TEMPLATE_ROOT` (default: `backend/templates/`) for directories containing `copier.yml`. Cached in `ALLOWED_TEMPLATES_CACHE`.
- **API endpoints**:
  - `GET /templates` — list available template names
  - `GET /templates/{name}/questions` — parse `copier.yml` and return question schema
  - `POST /generate` — run Copier in a temp dir, return ZIP
  - `POST /publish` — accept a ZIP + GitHub token, create repo, push initial commit
  - `POST /publish/generate` — generate + publish in one step
  - `POST /auth/github/exchange` — OAuth code-for-token exchange
  - `GET /github/orgs` — list user's GitHub orgs
- **GitHub integration**: Uses `httpx` for GitHub API calls, shells out to `git` CLI for init/commit/push.
- **Environment variables**: `TEMPLATE_ROOT`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_REDIRECT_URI`.

### Frontend (`frontend/`)

Vue 3 + TypeScript + Vite + Tailwind CSS. No router — single-page wizard flow.

- `App.vue` — top-level layout and step orchestration
- `components/TemplatePicker.vue` — template selection step
- `components/QuestionsForm.vue` — dynamic form built from template questions
- `components/PublishPanel.vue` — GitHub publish UI
- `lib/api.ts` — axios-based API client (all backend calls)
- `auth/github.ts` — GitHub OAuth PKCE flow, token storage
- `types.ts` — shared TypeScript interfaces (`TemplateQuestion`, `GenerateRequest`)

### Adding a New Template

Add a directory under `backend/templates/` with a `copier.yml` (or `copier.yaml`). The backend discovers it automatically (restart or clear the template cache). See `backend/templates/python_click/` for an example.
