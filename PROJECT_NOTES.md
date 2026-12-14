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

1. On **Jobs**, click **New job**, keep **Files** selected and upload these from `samples/crm_customer/`:
   - Source schema: `source_schema.sql`
   - Sample rows: `source_sample.csv` (made-up people; without it the agent cannot check dates and numbers)
   - Target schema: `target_schema.sql`
   - Under **Extra context**: `history.csv`, `ref_customer_type.csv`, system code `CRM`, lookup table `REF.REF_CUSTOMER_TYPE`
2. Click **Run agent**, then **Review**.
3. On **Map**, approve the recommended rows and decide the rest. `RISK_CATEGORY` has no source column, so write a rule for it, for example `'LOW'`.
4. Continue through **Transform**, **Validate** and **Deploy**.

To try joins, use `samples/retail_orders/`: `source_schema.sql`, all four CSV files together as **Sample rows**, and `target_schema.sql`. On **Map > Joins**, change the join to `CRM.CUSTOMER_ADDRESS` to use the latest `UPDATED_DT`, because some customers have two addresses.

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
- Deployments are marked as simulated, because no SQL is run.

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

### Mapping agent (13 December)
- The agent now reads the uploaded files and maps them. It no longer returns a stored sample.
- It reads `CREATE TABLE` files from Databricks, Snowflake, Postgres, SQL Server, Oracle, MySQL and BigQuery, or a CSV of columns.
- It scores each source column on name, description, data fit and past mappings, then picks a rule and writes the SQL.
- It warns about values that will not load: bad dates, non-numbers, text that is too long, missing lookup codes and empty required columns. Any warning sends the row to review.
- Sensitive columns are always masked and reviewed, and their values are kept out of the spec.
- Mappings saved to the Library are used as evidence in later jobs.
- New test data: `samples/erp_orders/`. To teach the agent a new abbreviation, add it to `backend/app/agent/words.py`.
- Fixed: undoing a decision after generating SQL left the old decision in the SQL.

### Saved data (13 December)
- Jobs, review decisions, generated SQL, check results, deployment runs and the library now survive restarts and rebuilds.
- Each decision is saved as you make it. The **Jobs** page lists them to reopen or delete.
- Refreshing the page returns to the same job and page.
- It is all in one SQLite file, `rainai.db`, in the Docker volume `rainai-data`. Uploaded files and their rows are not kept; the column profiles are.
- `docker compose down` keeps the data. **`docker compose down -v` deletes it.**
- Back up: `docker compose cp rainai:/app/data/rainai.db ./rainai-backup.db`

### Enterprise look (13 December)
- **Sidebar:** dark and full height in every theme, with two-tone icons. Each step shows where it stands, such as "5 to review". It can be collapsed, and the choice is saved.
- **Jobs:** now the home page. Counts filter the list, and each job shows its progress and next step.
- **New job:** source and target side by side, with every optional field visible.
- **Top bar:** shows the open mapping; click **Jobs** to go back to the list.
- Fixed: a gap can be rejected from its details panel; refused fields give a readable message; the status shows Offline when the server stops; the API page lists every endpoint.

### Real test load (14 December)
- **Validate** runs the generated SQL on the sample rows in a temporary in-memory database (DuckDB), with the target's types, lengths and required columns.
- It shows how many rows load, and names the column, row and reason for each failure. Any failure blocks **Deploy**.
- It also reports values that became empty, rows repeated by a lookup file with duplicate codes, and text loaded without a CAST.
- If the SQL uses a function DuckDB does not have, the result is "Load not tested", not a pass.
- Sample rows stay in memory only, for the 20 most recent jobs. After a restart, **Validate > Rerun** asks for the files again.
- Check messages can quote a failing value, and are saved with the job. Values from columns recognised as personal are never quoted.
- The SQL cannot read files or use the network, and stops after 20 seconds.
- Passing is strong evidence, not proof: DuckDB stands in for Databricks, and only the sample (up to 1,000 rows) is tested.
- Fixed: one bad date, such as `31/31/2025`, no longer flips the day and month order for the whole column.

### Login, roles and history (14 December)
- Everyone signs in first, viewers too. The app always opens on the sign-in page.
- While there are no accounts, that page has a button to create the admin account. There is no default password. Passwords need 12 characters.
- **Users** (admins): add people, set their role, give a new temporary password, or remove access. People replace a temporary password when they sign in.
- **Roles**, each including the ones before: **Viewer** sees everything; **Reviewer** starts jobs, decides mappings and runs checks; **Release manager** deploys and deletes jobs; **Admin** manages users. The server enforces them, not only the UI.
- **History:** who approved, edited, rejected, reopened, generated, checked, deployed or deleted, and when. It can be searched and exported. It stays after a job is deleted, and nothing in the app can change it.
- A decided mapping shows who signed it. The name comes from the sign-in, so it cannot be typed in.
- If two people change one job at once, the second is told who was first and sees their version. Nothing is overwritten silently.
- The server now also refuses to deploy without SQL and passing checks, or to TEST before DEV.
- Sign-in lasts 12 hours (`RAINAI_SESSION_HOURS`). Five wrong passwords cause a one-minute pause.
- No admin can sign in? `docker compose exec rainai python -m app.reset_password USERNAME`
- Decisions made before this version have no name, because nobody was signed in.

### Joins between source tables (14 December)
- A job can read up to 12 source tables. Upload their `CREATE TABLE` statements in one file or several, and one sample file per table.
- The agent picks the main table, whose rows become the target rows, unless you name it in **Main table**.
- It finds the keys from foreign keys, column names and the sample values, and measures each join: how many rows find a match, and how many rows share a key.
- **Map > Joins** shows each join to approve, change or reject. You can choose the keys, keep or leave out rows without a match, use only the latest row per key, and filter the joined table.
- SQL is not written while a join it needs is marked Review or Gap. Joins marked Ready go in without a click, like Ready columns. Joins nobody uses are left out of the SQL.
- **Validate** runs the joins on the sample rows. It reports rows without a match, rows left out, and which table makes rows repeat.
- Columns of a joined table are written `customers.CITY`; columns of the main table are written `src.CUST_ID`.
- Without sample rows a join cannot be measured, so it goes to review unless a foreign key declares it.
- Limit: each table can be joined once, so a billing and a shipping address from the same table need a view or a second job.

### Databricks connection (14 December)
- **Off until you set it up.** The steps are under "Connect Databricks" in `README.md`. Until then, files and simulated deployments work as before.
- **New job > Database:** search and choose up to 12 source tables, and the target table from the DEV catalog. The agent reads their columns, keys and up to 1,000 sample rows, plus the rows of joined tables that belong to them.
- Sample rows are kept in memory only. After a restart, **Validate** reads them again by itself.
- **Deploy** loads DEV and TEST. The load fills a temporary table (`_rainai_run_…`), checks it, and only then writes to the target in one INSERT, which Delta applies completely or not at all.
- The checks: every column exists, required columns are filled, values fit their type and length, joins do not repeat rows, and a declared primary key has no duplicates.
- If the target already has rows, the app asks whether to add to them or replace them. Each run shows the `RESTORE TABLE` statement that undoes it.
- TEST needs a DEV run of the same SQL. PROD stays off.
- If contact is lost during the last step, the run says that the load may or may not have finished, so look at the table first.
- Sign-in details are read from `.env` only. They are never saved, logged or shown.
- People can only read the catalogs listed in `.env`. A hand-written rule cannot read other tables or call functions that reach outside, such as `secret()` or `ai_query()`.
- **Tested against a stand-in server, not a real Databricks workspace.** Run `python -m app.check_databricks` first, then try a small table in DEV.
- Limits: Delta or Iceberg tables in Unity Catalog, names with only letters, digits and underscores, and the target table must exist.

## Where things are

| What | Where |
|---|---|
| Theme colors and all styles | `frontend/src/styles.css` |
| Pages | `frontend/src/app/pages/` |
| Shared UI pieces | `frontend/src/app/shared/` |
| UI state and API calls | `frontend/src/app/core/studio.store.ts` |
| API routes | `backend/app/api/routes/` |
| Mapping agent | `backend/app/agent/` |
| Joins | `backend/app/agent/joins.py`, `frontend/src/app/pages/joins.component.ts` |
| Test load (DuckDB) | `backend/app/services/testload.py` |
| Databricks | `backend/app/services/databricks.py` (connection), `source.py` (reading), `deploy.py` (loading) |
| Login and roles | `backend/app/services/auth.py`, `frontend/src/app/core/auth.store.ts` |
| Saved data (SQLite) | `backend/app/storage/store.py` |
| Docker setup | `Dockerfile`, `docker-compose.yml` |

## Not built yet

- [ ] **Joining the same table twice**, for example billing and shipping addresses.
- [ ] **PROD deployments,** with a second person to approve them.
- [ ] **Scheduled loads:** a deployment runs once, when someone clicks Deploy.
- [ ] **Other databases** than Databricks.
- [ ] **AI model:** matching uses word lists and rules, not an AI model. `RAINAI_LLM_MODEL` and `ANTHROPIC_API_KEY` have no effect yet.
- [ ] **HTTPS:** needed before people on other computers use the app. Then set `RAINAI_COOKIE_SECURE=true`.
- [ ] **Company sign-in (SSO):** accounts are the app's own.

## Commits

- `70c5c97` Align the API with the UI and label simulated runs
- `091a60d` Redesign the frontend with three themes and serve it from Docker

To send local commits to GitHub, run `git push origin main` and sign in when asked.
