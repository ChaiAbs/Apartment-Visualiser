# Apartment Visualiser · built for PRiMAX

Turn a 2D apartment floor plan into a **furnished 3D model** and photo-real **AI renders** in the project's brand, checked against the plan.

**Live:** [primax-validator.onrender.com](https://primax-validator.onrender.com) · open **About** in the app for what changed in v2 and why.

![3D model](screenshots/4-model.png)

## How it works

```mermaid
flowchart TD
  A["Upload a zip<br/>plan PDF · brand guide · photos"] --> V{"Is there a<br/>floor plan?"}
  V -- no --> X["Refused straight away<br/>no AI used"]
  V -- yes --> B["Read the plan<br/>walls · rooms · scale · terraces"]
  A --> C["Claude reads the brand<br/>into a style card"]
  B --> D["3D model + furniture"]
  D --> E["Furnished plan drawn<br/>in the brand colours"]
  C --> E
  E --> F["NanoBanana makes it photo-real"]
  F --> G["Code checks each image"]
  G --> H["Best shown first<br/>pick another · regenerate one"]
```

1. **Check the upload.** The zip needs a floor plan drawn as a PDF. A PDF only counts as the plan if code finds wall shapes *and* named rooms (Bed 01, Kitchen…) in it, so a brand guide or a scanned plan is refused at once, before any AI is called. The brand guide and photos are optional: without them, default colours and finishes are used and the app says so.
2. **Read the plan.** Code reads the walls, room names and scale straight from the PDF, and finds terraces from the paving drawn on it. No AI, so the geometry is exact.
3. **Build the 3D model.** Furniture is placed by rules (beds against walls, nothing in front of doors) and shown in the browser with Three.js.
4. **Read the brand.** Claude reads the brand guide and photos once into a style card: colours and finishes.
5. **Make renders.** Code draws the furnished plan in those colours. NanoBanana only makes it look real, three versions at once.
6. **Check them.** Code compares each image with what it drew: are the walls still there, was anything added to empty floor, is the floor the right finish, are the brand colours kept? The real walls and room names are painted back on top. The best one is shown first; you can pick another, turn labels off, and download.
7. **Regenerate one.** Don't like a render? **Regenerate** remakes just that one, up to 2 times per render. Click several and they queue up and run in turn.

The project page has two tabs, **3D model** and **AI renders**, and one progress bar in two steps: **3D model** (steps 2–4; the model appears when this is done, in the brand colours), then **renders** (steps 5–6), which start by themselves. Slow work runs as background jobs in a queue, one job per project at a time, so the page stays responsive. Each visitor gets their own projects.

## Screenshots

| | |
|---|---|
| **Projects**<br>![Projects](screenshots/1-projects.png) | **New project**: name required, one zip<br>![New project](screenshots/2-new-project.png) |
| **Making renders**: 3D model done, renders running<br>![Rendering](screenshots/3-rendering.png) | **3D model**<br>![3D model](screenshots/4-model.png) |
| **AI renders**: best first, pick another, regenerate one<br>![Renders](screenshots/5-renders.png) | **Labels off**, ready to download<br>![No labels](screenshots/6-no-labels.png) |
| **About**: what changed in v2<br>![About](screenshots/7-about.png) | |

## Run it locally

Needs Python 3.13 and Node 22.

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY and NANOBANANA_API_KEY (or IMAGE_PROVIDER=google + GEMINI_API_KEY); see .env.example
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

## Tests

```bash
pytest                          # 50 backend tests: plan reading, upload checks, jobs and queueing, API
cd frontend && npx vitest run   # 10 frontend tests
```

Both run on every push (GitHub Actions).

## Tech stack

FastAPI · SQLite · React 18 + TypeScript + Vite · Three.js · PyMuPDF · NumPy/SciPy · Claude (`claude-opus-5-5` by default, set `CLAUDE_MODEL` to change) · NanoBanana · Docker · GitHub Actions · Render
