# Step-by-step setup and run guide

This guide takes you from an unzipped folder to the app running in your
browser, then to running the tests, using real data and deploying. No prior
Django or React experience is needed. Each step says what you should see when
it worked.

The project has two parts that run side by side:

* **backend/**: the Django API (Python). It plans routes, fetches weather and
  scores risk. It runs on http://localhost:8000.
* **frontend/**: the React app (Node). It's the page you use. It runs on
  http://localhost:5173 and talks to the backend.

You can run everything **without any API keys**. The backend then uses built-in
simulated places, routes and weather, and the app shows a "Sample data" badge.

---

## 1. Install the tools (once)

| Tool | Version | Check it with | Get it from |
|---|---|---|---|
| Python | 3.12 or newer | `python3 --version` (Windows: `py --version`) | https://www.python.org/downloads/ |
| Node.js | 20 or newer (includes npm) | `node --version` and `npm --version` | https://nodejs.org/ (the LTS version) |
| Git (optional, for GitHub) | any | `git --version` | https://git-scm.com/downloads |

On Windows, tick **"Add Python to PATH"** in the Python installer.

You'll need **two terminal windows**: one for the backend, one for the frontend.
On macOS, use Terminal. On Windows, use PowerShell. On Linux, use any terminal.

## 2. Unzip the project

Unzip `weather-truck-routing.zip` anywhere, for example into your Documents
folder. You should see:

```
weather-truck-routing/
├── README.md        project overview
├── docs/            this guide and the full README
├── backend/         Django API
└── frontend/        React app
```

In both terminals, go into the folder:

```bash
cd path/to/weather-truck-routing
```

## 3. Start the backend (terminal 1)

```bash
cd backend
```

**3.1 Create a virtual environment.** This keeps the project's Python packages
separate from the rest of your computer.

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
py -m venv .venv
.venv\Scripts\Activate.ps1
```

Your prompt now starts with `(.venv)`. If PowerShell refuses to run the script,
run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

**3.2 Install the packages.**

```bash
pip install -r requirements-dev.txt
```

It ends with `Successfully installed ...`.

**3.3 Create your settings file.**

```bash
# macOS / Linux
cp .env.example .env

# Windows
copy .env.example .env
```

The defaults work as they are: debug mode on and simulated data allowed.

**3.4 Initialize Django's built-in tables (first run only).**

```bash
python manage.py migrate
```

This applies Django's `contenttypes` migrations to the local SQLite database.
The API itself remains stateless.

**3.5 Run it.**

```bash
python manage.py runserver
```

You should see `Starting development server at http://127.0.0.1:8000/`.
Django also prints a standard warning that `runserver` is for development;
that warning is expected and is not an error.
Open http://localhost:8000/api/v1/health in your browser. It should show
`{"status":"ok", ...}`.

Leave this terminal running. To stop the server later, press `Ctrl+C`.

## 4. Start the frontend (terminal 2)

```bash
cd frontend
npm install        # first time only, takes a minute
npm run dev
```

You should see `Local: http://localhost:5173/`. Open that address.

The header shows a status pill: **Sample data** (yellow) means the backend is
up and using simulated data. **Server offline** (red) means the backend from
step 3 isn't running.

No frontend settings file is needed for local use. The frontend forwards
`/api` calls to `localhost:8000` on its own.

## 5. Plan a trip

1. **Origin:** type `Denver` and pick "Denver, CO" from the list.
2. **Destination:** type `Chicago` and pick it.
3. **Departure:** any time in the next 7 days. "Leave now" fills in the next
   quarter hour.
4. **Load weight:** `42000`.
5. **Weather checkpoint every:** 10, 25 or 50 mi.
6. Press **Plan routes**.

You should get three ranked routes, a "Why route 1 is recommended" box, a
comparison table, and a map with the routes and a weather heatmap. Drag the
slider at the bottom of the map, or press ▶, to play the weather over 48 hours.
Switch the layer between Risk, Wind, Rain and Snow. Tap a checkpoint dot for
its ETA, weather and reasons.

With simulated data, Denver to Chicago passes a storm, so the routes differ.

## 6. Use real data (optional)

Real truck routes need a **HERE** API key. The free tier is enough for testing.
Weather from Open-Meteo needs no key.

**6.1 Get a HERE API key**

1. Create a free account at https://platform.here.com/.
2. Open **Access Manager**, then **Apps**, then **Register new app**. Give it a
   name.
3. Open the app, go to the **Credentials** tab, choose **API Keys**, and press
   **Create API key**.
4. Copy the key.

HERE's own walkthrough, in case the screens have moved:
https://docs.here.com/here-kb/docs/how-to-create-an-app-id-api-key-and-token-credentials-on-here-s-platform

**6.2 Add it to the backend.** Open `backend/.env` in a text editor and set:

```
HERE_API_KEY=paste-your-key-here
```

Optional: add a TomTom key (`TOMTOM_API_KEY`, from https://developer.tomtom.com/)
as a fallback router.

**6.3 Restart the backend.** Press `Ctrl+C` in terminal 1, then run
`python manage.py runserver` again. The pill in the app should now say
**Live data**.

Keep your key secret. `.env` is listed in `.gitignore`, so Git won't upload it.

## 7. Run the tests (optional, recommended)

Backend, in terminal 1 with `(.venv)` active:

```bash
cd backend
pytest              # 446 tests, about 10 seconds, no internet needed
ruff check .        # lint: "All checks passed!"
```

Frontend, in terminal 2:

```bash
cd frontend
npm test            # 68 tests
npm run typecheck   # TypeScript, no output means no errors
npm run lint
npm run build       # production build into frontend/dist/
```

## 8. Settings you might change

All backend settings are in `backend/.env`, with comments. The ones you're
most likely to touch:

| Setting | What it does |
|---|---|
| `MOCK_WEATHER_SCENARIO=storm` or `calm` | Simulated weather with or without a storm. |
| `ALLOW_MOCK_FALLBACK=true` | Use simulated data when a key is missing or a service is down. Turn it off in production. |
| `TARE_WEIGHT_LB=35000` | Empty truck weight added to the load for the router. |
| `NO_TRAVEL_RANKS_LAST=true` | Any No Travel stretch puts a route last. |
| `PLAN_RATE_LIMIT=30/hour` | Plans allowed per visitor per hour. |

The full list is in [README.md](README.md#configuration).

## 9. Put it on GitHub (optional)

1. Create an empty repository on https://github.com/new. Don't add a README.
2. In the `weather-truck-routing` folder:

```bash
git init
git add .
git commit -m "Weather-aware truck routing"
git branch -M main
git remote add origin https://github.com/YOUR-NAME/YOUR-REPO.git
git push -u origin main
```

Before pushing, run `git status` and check that no `.env` file is listed.

## 10. Deploy (host it online)

Any host that runs Python and serves static files works. One common setup is
the backend on a Python host (for example Render, Railway or Fly.io) and the
frontend on a static host (for example Netlify, Vercel or Cloudflare Pages).
Menus differ between hosts, so the steps below say *what* to set, not where to
click.

**10.1 Backend**

* **Root folder:** `backend`
* **Build command:** `pip install -r requirements.txt`
* **Start command:** `gunicorn config.wsgi --bind 0.0.0.0:$PORT`
* **Environment variables:**

| Variable | Value |
|---|---|
| `DJANGO_DEBUG` | `false` |
| `DJANGO_SECRET_KEY` | a long random string, e.g. from `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DJANGO_ALLOWED_HOSTS` | your backend's host name, e.g. `truck-api.onrender.com` |
| `CORS_ALLOWED_ORIGINS` | your frontend's URL, e.g. `https://truck-routing.netlify.app` |
| `HERE_API_KEY` | your HERE key |
| `TRUSTED_PROXY_COUNT` | `1` (hosts like these put one proxy in front of your app) |
| `ALLOW_MOCK_FALLBACK` | `false` for real use, or `true` for a demo without keys |
| `REDIS_URL` | optional; needed if you run more than one worker |

Then open `https://YOUR-BACKEND/api/v1/health`. It should return `"status": "ok"`.

**10.2 Frontend**

* **Root folder:** `frontend`
* **Build command:** `npm ci && npm run build`
* **Publish folder:** `dist`
* **Environment variable:** `VITE_API_BASE_URL=https://YOUR-BACKEND` (no
  trailing slash). It's read at build time, so rebuild after you change it.

Open the frontend URL and plan a trip. If the pill says **Server offline**,
check `VITE_API_BASE_URL` and that the backend's `CORS_ALLOWED_ORIGINS` exactly
matches the frontend URL, including `https://`.

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| `python3: command not found` | Install Python (step 1). On Windows use `py`. |
| `ModuleNotFoundError: No module named 'django'` | The virtual environment isn't active. Run the `activate` line from step 3.1. |
| `DJANGO_SECRET_KEY is required` | You have no `backend/.env`. Do step 3.3. |
| Pill says **Server offline** | Start the backend (step 3). Check http://localhost:8000/api/v1/health. |
| Port already in use | Stop the other program, or run `python manage.py runserver 8001` and `npm run dev -- --port 5174`. If you change the backend port, set `VITE_API_PROXY_TARGET=http://localhost:8001` in `frontend/.env`. |
| "Departure time out of range" | Pick a time from now up to 7 days ahead, in the origin's local time. |
| "Too many requests" | You hit the rate limit. Wait, or raise `PLAN_RATE_LIMIT` in `backend/.env`. |
| Map area says WebGL isn't supported | Turn on hardware acceleration in your browser, or try another browser. |
| Map has no streets, only routes and weather | The base map server is unreachable from your network. Routes and weather still work. |
| `npm install` fails | Update Node to the LTS version (step 1), delete `frontend/node_modules`, and try again. |
