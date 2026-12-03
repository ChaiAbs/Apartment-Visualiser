# PRiMAX · Apartment Visualiser

Turn a 2D apartment floor plan into a **furnished 3D model** and photo-real **furnished renders**, checked against the plan.

Upload a zip with the floor plan PDF, the project's brand guide and a few reference photos. The app reads the walls and room labels straight from the PDF, builds an exact 3D model in the browser and furnishes it by rules, cleans the plan, then uses AI only for what AI is good at here: photo-real finishes and style. Every AI image is checked by code for hallucinations and brand fidelity before anyone sees it.

![3D model](screenshots/4-model.png)

---

## How it works

```mermaid
flowchart LR
  B["Browser<br/>React + TypeScript + Three.js"] -->|"POST /api/projects (zip)"| API["FastAPI<br/>quick requests only"]
  B -->|"GET /api/projects/:id · /api/jobs/:id"| API
  API --> DB[("SQLite<br/>users · projects · jobs · renders")]
  API --> FS[("Project folders<br/>plans · renders")]
  W["Workers<br/>(threads or separate processes)"] -->|"claim next queued job"| DB
  W --> FS
  W --> AI["Claude · NanoBanana"]
```

Each upload creates a project and a **prepare** job; when it finishes, the worker queues a **render** job by itself (**Try again** queues another). A job is a row in the `jobs` table.

- **Claiming:** workers take the oldest queued job with one locked update, so no job runs twice.
- **Progress:** workers report progress back to the row, and send a "still working" signal every 20 seconds, even while waiting on a slow AI call.
- **Crashes:** if the signals stop, the job is retried. A worker that turns out to be alive after all can't overwrite the retry's result.
- **Browser:** while a job runs, the page asks `GET /api/projects/:id` every second.

| Stage | What happens | AI? |
|---|---|---|
| **Prepare** | Find the wall shapes (dark filled paths) and room labels in the PDF. Work out the scale from the labelled room sizes. Draw the clean plan and build the 3D model. Claude reads the brand guide and the permanent finishes from the photos, in parallel | Claude, for brand and finishes only |
| **Render** | Code draws the furnished plan in the project's colours. NanoBanana restyles it 3 times in parallel into a photo-real top-down still. Code checks each one, paints the real walls and room names back on top, and picks the best that passed. Another round runs only if none passed | NanoBanana |

### Reading the floor plan

Architect PDFs usually draw walls as solid dark fills, furniture and tiles as thin lines, and room names as text. `app/floorplan.py` uses that:

1. **Walls**: dark filled shapes, keeping only the biggest cluster, so logos in the info panel are dropped.
2. **Rooms**: an upper-case label with a `W x D` line just below it.
3. **Scale**: from each label, measure to the nearest walls left/right and up/down, compare with the written size, and take the median.
4. **Clean plan**: redraw only the walls and room names. No furniture, tiles, dimensions or branding.
5. **3D**: walls become boxes. The indoor floor is found by bridging openings and filling the enclosed area.
6. **Terraces and balconies**: whatever they're called, wherever the plan draws outdoor floor. Everything the drawing encloses outside the indoor floor is paving, plus any area drawn as a grid of long straight lines (how architects draw tiles) joined onto it. That second part takes back the strip of terrace the indoor fill spills into, because glass doors are drawn as thin lines, not walls. Outdoor rooms keep their furniture on their paving.
7. **Furniture** (`app/furnish.py`): each room's rectangle is grown out from its label until walls stop it (open-plan rooms are split halfway between labels). Its edges are sorted into wall, window and doorway. Then rules by room type place the pieces: beds and sofas back onto solid walls, the kitchen runs along the longest wall, bathroom fittings line up from a corner, and nothing goes in front of a doorway or overlaps a wall or another piece. Pieces are drawn in the browser from simple shapes, in colours from the brand guide.

If the PDF has no vector walls (a scan), the app falls back to cropping the image and asks Claude for the room list.

### Hallucination and brand fidelity

Dropping a plan into an image model gives something that looks right but quietly moves walls, ignores the finishes, misses the brand and invents things, differently every run. The fix here is to give the model as little to decide as possible, and to check what it returns with code rather than with another AI.

1. **Give it less to invent.** NanoBanana never sees the bare plan. It gets a flat top-down drawing made by code (`app/styleplan.py`): exact walls, the furniture already placed, the floor in the specified finish and soft furnishings in the brand colours. The prompt also lists exactly what is in each room ("Kitchen: one straight bench along the wall, no island"). Its only job is to make that drawing look real.
2. **Check it with code** (`app/checks.py`). Because we drew the input, we know where every wall, piece and empty bit of floor is. After lining the AI image up with the drawing:

   | Check | What it measures | Passes when |
   |---|---|---|
   | Walls kept | share of real wall pixels still dark walls | ≥ 85% |
   | Added to empty floor | floor that should be empty but now has something on it (islands, wardrobes, extra walls) | ≤ 2% |
   | Floor vs finish | colour difference (ΔE) between the floor and the finishes schedule | ≤ 18 |
   | Brand colours kept | share of the distinctive brand colour we drew that survived | ≥ 50% |

   Each render gets a pass/fail and a score out of 100, plus an image showing what was flagged. The best that passed is chosen; if none passed, another round runs.
3. **Put the truth back on top.** The final image has the exact PDF walls and the room names painted over the AI output, so walls and labels can never be wrong in what a buyer sees.
4. **Consistent across a development.** Lots can be created as "same development as" another project. They reuse its style card (brand colours and finishes, read by Claude once), and its chosen render is sent to NanoBanana as the style to match, so lots in one development look like each other and different from other developments.

**Tuning on real renders.** The first real run had every wall within 97–100% but showed NanoBanana inventing a kitchen island in all 6 renders and turning the sofa into a bed. Redrawing the sofa, listing each room's contents in the prompt and drawing terraces as stone took it to 2 of 3 passing on the next run. The floor check was then tuned on those 6 renders so the 4 with an invented island fail (4–18% of empty floor changed) and the 2 clean ones pass (0–1.3%), while ignoring shadows and wood grain.

**Known limits:** the floor check catches anything added that differs from the floor in colour or brightness; something the same colour and brightness as the floor can slip through. Furniture rules don't know where windows face or which wall a door swings against, so a layout can be sensible but not what a designer would pick. Curved walls are approximated by small steps. Paving is found from long straight grid lines; a terrace drawn without a tile grid gets paving only where it lies outside the walls' outline. Several apartments on one page are treated as one.

---

## Screenshots

| | |
|---|---|
| ![Projects](screenshots/1-projects.png) **Projects**: the first page lists your projects; open one or start a new one | ![New project](screenshots/2-new-project.png) **New project**: name it, pick the development it belongs to (to reuse its style card), and drop a zip |
| ![Preparing](screenshots/3-preparing.png) **Preparing**: walls and rooms are read from the PDF, then Claude reads the brand and finishes | ![3D model](screenshots/4-model.png) **3D model**: walls from the PDF, terraces paved where the plan draws paving, furniture placed by rules in the brand colours. Furniture switch |
| ![Renders](screenshots/5-renders.png) **Renders**: start by themselves. The best that passed is shown big with its checks; click a thumbnail to switch. Labels switch, Download | ![Flagged](screenshots/6-flagged.png) **Show flagged**: red marks what the AI added to empty floor (here an island, benches and a plant), blue a lost wall. Only for looking; downloads never include it |

---

## Run it locally

Needs Python 3.13 and Node 22.

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY, NANOBANANA_API_KEY, and FAL_KEY (local only, to share the plan with NanoBanana)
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

## Project structure

```
app/
  main.py         API routes (FastAPI), session cookie, serves the built frontend
  db.py           SQLite schema and queries: projects, jobs (claim, heartbeat, sweep), renders
  worker.py       the worker loop: claim → run → record, with a heartbeat while it works
  stages.py       what each job does: prepare, render
  floorplan.py    walls, rooms, scale, clean plan and 3D model from the PDF
  furnish.py      room shapes, doorways and rule-based furniture placement
  styleplan.py    the furnished plan NanoBanana restyles; puts the real walls and names back on top
  checks.py       hallucination and brand checks on every AI image
  ingest.py       unpacks the zip; finds the floor plan by its content, not its name
  storage.py      per-project folders and signed links
  ai/             Claude (structured outputs, reads brand + finishes), NanoBanana, file hosting
frontend/src/
  App.tsx         layout; everything on screen is worked out from the project's stage
  stage.ts        where the user is in the flow, from the project alone (tested)
  components/     ModelViewer (Three.js), Renders, JobBar, Sidebar, Upload
tests/            pytest suite with a generated floor plan
```

## Tech stack

FastAPI · SQLite · React 18 + TypeScript + Vite · Three.js · PyMuPDF · NumPy/SciPy · Claude (`claude-opus-5-5` by default, set `CLAUDE_MODEL` to change) · NanoBanana · Docker · GitHub Actions · Render
