# RAINAI Data Mapping Studio: project notes

Work done on 12 and 13 December 2026, how to run the app, and what is left to build.

## Run the app

Run these from the project folder. The app opens at http://127.0.0.1:8000 (API docs: http://127.0.0.1:8000/docs).

| Task | Command |
|---|---|
| Start | `docker compose up -d` |
| Rebuild after code changes | `docker compose up --build -d` |
| View logs | `docker compose logs -f` |
| Check status | `docker compose ps` |
| Stop | `docker compose down` |

Only this computer can open the app, because the port is bound to `127.0.0.1`.

## Try the sample job

1. On **Discover**, choose **Files** and upload these from `samples/crm_customer/`:
   - Source schema: `source_schema.sql`
   - Target schema: `target_schema.sql`
2. Click **Run agent**, then **Review**.
3. On **Map**, approve the recommended rows and decide the other three. `RISK_CATEGORY` has no source column, so write a rule for it, for example `'LOW'`.
4. Continue through **Transform**, **Validate** and **Deploy**.

## What changed

### Docker
- The app runs in one container that serves both the UI and the API.
- The port changed from `8000:8000` to `127.0.0.1:8000:8000`.
- Docker builds the UI from `frontend/`. Set `UI_BUILD=reference` to serve the earlier prebuilt UI instead.

### Blank page fix
- Angular crashed at startup because `zone.js` was not in the build. It is now listed in `frontend/angular.json`.

### Backend
- Connections, reviews, validation, deployments and library now use the formats the UI expects.
- Generated SQL is checked for syntax errors with `sqlglot`.
- Test loads and deployments are marked as simulated, because no SQL is run.

### Frontend redesign
- The placeholder pages are built: Discover, Map, Transform, Validate, Deploy, Library and API.
- Three themes: Ocean, Midnight and Sunset. The choice is saved in the browser.
- Numbered sidebar, summary tiles, status chips, confidence bars and a detail drawer.
- The layout adapts to narrow screens.
- Keyboard shortcuts are removed.
- Dropped from the earlier UI: the confidence threshold slider, agent replay, glossary and global search box.

### Interactive UI (13 December)
- **Discover:** drop files onto the form; click a column to see its data and the mappings that use it; click a tile to filter.
- **Map table:** sort by column header, tick rows to approve or reject together, and approve or reject from the row itself.
- **Map lineage:** hover to trace a column. Drag a source onto a target to remap it, or click one and then the other. Nothing changes until you save the SQL.
- **Map drawer:** previous and next buttons, one-click alternatives, column insert buttons, and a warning when a sensitive column is not masked.
- **Transform:** hover or click a column to find it in the code.
- **Validate and Deploy:** filter checks by result, jump from a problem to its mapping, and expand a run to see its checks.
- **Top bar:** the job status is a button that goes to the next step.
- Changing a mapping's source updates its PII flag, rule type and the unused column list, so the checks stay correct.

## Where things are

| What | Where |
|---|---|
| Theme colors and all styles | `frontend/src/styles.css` |
| Pages | `frontend/src/app/pages/` |
| Shared UI pieces | `frontend/src/app/shared/` |
| UI state and API calls | `frontend/src/app/core/studio.store.ts` |
| API routes | `backend/app/api/routes/` |
| Mapping agent | `backend/app/agent/` |
| Docker setup | `Dockerfile`, `docker-compose.yml` |

## Not built yet

- [ ] **Mapping agent:** every job returns the sample customer mapping, whatever files are uploaded. The `TODO` is in `backend/app/agent/pipeline.py`.
- [ ] **Saved data:** jobs and the library are kept in memory (`backend/app/storage/store.py`) and are lost when the container restarts.
- [ ] **Database connection:** the test load and deployments are simulated, and the listed connection is only a name.
- [ ] **AI model:** `RAINAI_LLM_MODEL` and `ANTHROPIC_API_KEY` have no effect yet.
- [ ] **Login:** there is none. Add one, and HTTPS, before other people use the app.

## Commits

- `70c5c97` Align the API with the UI and label simulated runs
- `091a60d` Redesign the frontend with three themes and serve it from Docker

To send local commits to GitHub, run `git push origin main` and sign in when asked.
