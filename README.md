# PRiMAX · Apartment Visualiser

Turn a 2D apartment floor plan into a **3D model**, **furnished renders** and a **short 3D video**.

Upload a zip with the floor plan PDF, the project's brand guide and a few reference photos. The app reads the walls and room labels straight from the PDF, builds an exact 3D model in the browser, cleans the plan, then uses AI only for what AI is good at here: finishes, furniture and style.

![3D model](screenshots/4-model.png)

---

## What's new in v2

Version 1 was a one-week prototype: it worked well for one person on one laptop, and the floor plan went to the image model as it was. Version 2 rebuilds it as a small full-stack product.

| | v1 | v2 |
|---|---|---|
| Floor plan | Sent to NanoBanana as-is | **Walls, rooms and scale read from the PDF with code** (no AI). Clean plan generated for the image model |
| 3D | AI video only | **Real 3D model** in the browser (Three.js), built from the PDF's walls. The AI video is still there |
| Room list | Claude read it from the image | Read from the PDF text. Claude is only a fallback for scanned plans |
| Users | One shared state: two users overwrote each other | Each visitor has their own projects. Every route is scoped to the session |
| Jobs | Ran in a thread inside the web server; one shared progress feed and Stop button | **Job queue in the database**, with separate workers, per-job progress, heartbeats, retries and Stop |
| Storage | Fixed file names on disk; floor plans uploaded to a public image host | **A folder per project**. Files are served only to their owner or through short-lived signed links |
| Picking a render | The judge's pick was final | All candidates shown side by side with scores. The user can overrule, with a version check so two tabs can't clash |
| Claude output | Free text, parsed with a hand-written JSON repair | **Structured outputs**: every reply is checked against a schema |
| Frontend | About 680 lines of plain JavaScript | **React + TypeScript** |
| Tests | One script | 21 backend tests, frontend type-check and tests, CI on every push |

---

## How it works

```mermaid
flowchart LR
  B["Browser<br/>React + TypeScript + Three.js"] -->|"POST /api/projects (zip)"| API["FastAPI<br/>quick requests only"]
  B -->|"GET /api/projects/:id · /api/jobs/:id"| API
  API --> DB[("SQLite<br/>users · projects · jobs · renders")]
  API --> FS[("Project folders<br/>plans · renders · videos")]
  W["Workers<br/>(threads or separate processes)"] -->|"claim next queued job"| DB
  W --> FS
  W --> AI["Claude · NanoBanana · Happy Horse"]
```

Each upload creates a project and a **prepare** job. The user then starts **render** and **video** jobs. A job is a row in the `jobs` table.

- **Claiming:** workers take the oldest queued job with one locked update, so no job runs twice.
- **Progress:** workers report progress back to the row, and send a "still working" signal every 20 seconds, even while waiting on a slow AI call.
- **Crashes:** if the signals stop, the job is retried. A worker that turns out to be alive after all can't overwrite the retry's result.
- **Browser:** while a job runs, the page asks `GET /api/projects/:id` every second.

| Stage | What happens | AI? |
|---|---|---|
| **Prepare** | Find the wall shapes (dark filled paths) and room labels in the PDF. Work out the scale from the labelled room sizes. Draw the clean plan and build the 3D model. Claude reads the brand guide and the permanent finishes from the photos, in parallel | Claude, for brand and finishes only |
| **Render** | The clean plan goes to NanoBanana 3 times in parallel. Claude Vision scores each against the room list (layout /10, nothing invented /10). The best is picked in code | NanoBanana, Claude Vision |
| **Video** | The picked render goes to Happy Horse (fal.ai) for a 4-second orbit video. ffmpeg takes a still | Happy Horse |

### Reading the floor plan

Architect PDFs usually draw walls as solid dark fills, furniture and tiles as thin lines, and room names as text. `app/floorplan.py` uses that:

1. **Walls**: dark filled shapes, keeping only the biggest cluster, so logos in the info panel are dropped.
2. **Rooms**: an upper-case label with a `W x D` line just below it.
3. **Scale**: from each label, measure to the nearest walls left/right and up/down, compare with the written size, and take the median.
4. **Clean plan**: redraw only the walls and room names. No furniture, tiles, dimensions or branding.
5. **3D**: walls become boxes. The indoor floor is found by bridging openings and filling the enclosed area.

If the PDF has no vector walls (a scan), the app falls back to cropping the image and asks Claude for the room list.

**Known limits:** curved walls are approximated by small steps. Glazed walls drawn as thin lines aren't walls, so the floor fill bridges gaps up to 4.5 m and can miss or cover parts of a terrace. Several apartments on one page are treated as one.

---

## Screenshots

| | |
|---|---|
| ![Projects](screenshots/1-projects.png) **Projects**: the first page lists your projects; open one or start a new one | ![New project](screenshots/2-new-project.png) **New project**: name it and drop a zip with the plan, brand guide and photos |
| ![Preparing](screenshots/3-preparing.png) **Preparing**: walls and rooms are read from the PDF, then Claude reads the brand and finishes | ![3D model](screenshots/4-model.png) **3D model**: built from the PDF's walls, in the finish colours from the photos. Cutaway or full-height walls |
| ![Clean plan](screenshots/5-clean.png) **Clean plan**: what the image model receives, next to the original | ![Renders](screenshots/6-renders.png) **Renders**: three candidates with the judge's scores and notes. Pick any one for the video |
| ![Video](screenshots/7-video.png) **Video**: Happy Horse orbit video and a still, ready to download | |

---

## Run it locally

Needs Python 3.13 and Node 22.

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY, NANOBANANA_API_KEY, FAL_KEY
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cd frontend && npm ci && npm run build && cd ..
uvicorn app.main:app --port 8000
```

Open http://localhost:8000. By default the workers run inside the web app. To run them as their own process instead:

```bash
RUN_WORKER_IN_PROCESS=0 uvicorn app.main:app --port 8000
python -m app.worker --threads 2      # start as many copies as you like
```

For frontend development with hot reload, run `npm run dev` in `frontend/`. It forwards `/api` to port 8000.

## Deploy on Render (free)

1. On Render, **New → Blueprint** and pick this repo. It reads `render.yaml` and builds the `Dockerfile`.
2. Fill in `ANTHROPIC_API_KEY`, `NANOBANANA_API_KEY`, `FAL_KEY`, and `PUBLIC_BASE_URL` (the service's `https://….onrender.com` address).

The free plan has no separate background workers and wipes the disk on restart. So the workers run inside the web process and the database lives in `/tmp`: projects don't survive a redeploy. On a paid plan, add a persistent disk (or Postgres) and run `python -m app.worker` as a background worker service.

## Tests

```bash
pytest -q                                   # backend: floor plan reading, job queue, API
cd frontend && npm run typecheck && npm test
```

The backend tests use a made-up floor plan drawn in code and replace every AI call, so they're free and run offline. They cover:
- walls, rooms and scale from the PDF
- 6 workers claiming 30 jobs with no job taken twice
- heartbeats keeping a slow job alive
- a crashed worker's job being retried, then failed
- a slow worker unable to overwrite its retry
- the version check on picking a render
- users not seeing each other's projects
- signed links
- the full upload → render → video flow

CI runs all of it, plus a Docker build, on every push.

## Project structure

```
app/
  main.py         API routes (FastAPI), session cookie, serves the built frontend
  db.py           SQLite schema and queries: projects, jobs (claim, heartbeat, sweep), renders
  worker.py       the worker loop: claim → run → record, with a heartbeat while it works
  stages.py       what each job does: prepare, render, video
  floorplan.py    walls, rooms, scale, clean plan and 3D model from the PDF
  ingest.py       unpacks the zip; finds the floor plan by its content, not its name
  storage.py      per-project folders and signed links
  ai/             Claude (structured outputs), NanoBanana, Happy Horse, file hosting
frontend/src/
  App.tsx         layout; everything on screen is worked out from the project's stage
  stage.ts        where the user is in the flow, from the project alone (tested)
  components/     ModelViewer (Three.js), Renders, JobBar, Sidebar, Upload
tests/            pytest suite with a generated floor plan
```

## Tech stack

FastAPI · SQLite · React 18 + TypeScript + Vite · Three.js · PyMuPDF · NumPy/SciPy · Claude (`claude-opus-5-5` by default, set `CLAUDE_MODEL` to change) · NanoBanana · Happy Horse on fal.ai · Docker · GitHub Actions · Render
