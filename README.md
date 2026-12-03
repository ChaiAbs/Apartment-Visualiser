# PRiMAX · Apartment Visualiser

Turn a 2D apartment floor plan into a **furnished 3D model** and photo-real **renders** in the project's brand, checked against the plan.

![3D model](screenshots/4-model.png)

## How it works

```mermaid
flowchart TD
  A["Upload a zip<br/>plan PDF · brand guide · photos"] --> B["Read the plan<br/>walls · rooms · scale · terraces"]
  A --> C["Claude reads the brand<br/>into a style card"]
  B --> D["3D model + furniture"]
  D --> E["Furnished plan drawn<br/>in the brand colours"]
  C --> E
  E --> F["NanoBanana makes it photo-real"]
  F --> G["Code checks each image"]
  G --> H["Best render"]
```

1. **Read the plan.** Code reads the walls, room names and scale straight from the PDF, and finds terraces from the paving drawn on it. No AI, so the geometry is exact.
2. **Build the 3D model.** Furniture is placed by rules (beds against walls, nothing in front of doors) and shown in the browser with Three.js.
3. **Read the brand.** Claude reads the brand guide and photos once into a style card: colours and finishes. Lots in the same development reuse it.
4. **Make renders.** Code draws the furnished plan in those colours. NanoBanana only makes it look real, three versions at once.
5. **Check them.** Code compares each image with what it drew: are the walls still there, was anything added to empty floor, is the floor the right finish, are the brand colours kept? The real walls and room names are painted back on top, and the best one that passed is shown.

Slow work runs as background jobs in a queue, so the page stays responsive and shows progress. Renders start by themselves once the plan is read.

## Screenshots

| | |
|---|---|
| **Projects**<br>![Projects](screenshots/1-projects.png) | **New project**<br>![New project](screenshots/2-new-project.png) |
| **Reading the plan**<br>![Preparing](screenshots/3-preparing.png) | **3D model**<br>![3D model](screenshots/4-model.png) |
| **Renders**: the best one, with its checks<br>![Renders](screenshots/5-renders-live.png) | **Show flagged**: red marks anything the AI added<br>![Flagged](screenshots/6-flagged.png) |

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

## Tech stack

FastAPI · SQLite · React 18 + TypeScript + Vite · Three.js · PyMuPDF · NumPy/SciPy · Claude (`claude-opus-5-5` by default, set `CLAUDE_MODEL` to change) · NanoBanana · Docker · GitHub Actions · Render
