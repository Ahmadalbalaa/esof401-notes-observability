# ESOF401 Final Assignment - Notes Service: Package, Deploy and Observe

Small REST API (Python / Flask) that is **packaged with Docker**, **built-tested-packaged automatically with GitHub Actions**, and **monitored with Prometheus + Grafana**.

| Phase | Tool | Where in this repo |
|---|---|---|
| Packaging | Docker + Docker Compose | `Dockerfile`, `docker-compose.yml` |
| Deployment (CI/CD) | GitHub Actions | `.github/workflows/ci.yml` |
| Monitoring | Prometheus + Grafana | `monitoring/` |

Student: **Ahmad Al Balaa** - ID: **20232022829**

![Architecture](docs/architecture.png)

## 1. The application

A tiny notes service. Notes are stored **in memory** (no database needed), so the container runs with a single gunicorn worker.

| Endpoint | Description |
|---|---|
| `GET /notes` | list all notes |
| `POST /notes` | create a note, JSON body `{"title": "...", "body": "..."}` |
| `GET /notes/<id>` / `DELETE /notes/<id>` | read / delete one note |
| `GET /health` | health check, returns `{"status": "ok", ...}` |
| `GET /metrics` | Prometheus metrics (request count, latency histogram, notes stored, app info) |
| `GET /simulate/slow?seconds=1.5` | demo helper: deliberately slow request |
| `GET /simulate/error` | demo helper: raises an error (HTTP 500 + ERROR log) |

Logs are **structured JSON**, one object per line on stdout, with levels INFO (successful requests), WARNING (4xx, slow operation) and ERROR (5xx, exceptions). Every line contains `student_name` and `student_id`.

## 2. Run everything (Docker Compose)

Requirements: Docker Desktop (or Docker Engine + Compose v2), at least 8 GB RAM.

```bash
git clone <your-repo-url>
cd <repo-folder>
cp .env.example .env        # student ID is already set in it
docker compose up --build -d
docker compose ps           # all three services should be "running" (app = "healthy")
```

| Service | URL | Login |
|---|---|---|
| Notes app | http://localhost:5000/health | - |
| Prometheus | http://localhost:9090 (Status > Targets, Alerts) | - |
| Grafana | http://localhost:3000 -> dashboard **"ESOF401 Notes Service"** | `admin` / value of `GRAFANA_ADMIN_PASSWORD` (default `admin`) |

### Generate traffic (normal requests + errors + slow requests)

```bash
python scripts/generate_traffic.py http://localhost:5000 40
```

Then look at: the Grafana dashboard (request rate, response-time percentiles, error ratio), Prometheus alerts (`HighErrorRate` fires after about 30 s of errors), and the JSON logs:

```bash
docker compose logs app                      # all logs
docker compose logs app | grep '"level": "ERROR"'   # error logs only
```

Stop everything: `docker compose down` (add `-v` to also delete stored data).

## 3. Run the tests locally (no Docker needed)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m app                                         # dev server on http://localhost:5000
```

## 4. CI/CD pipeline (GitHub Actions)

`.github/workflows/ci.yml` runs on every push / pull request to `main`:

1. **build** - install dependencies, compile the code
2. **test** - run the unit tests
3. **package** - validate `docker-compose.yml`, build the Docker image, smoke-test the running container (`/health`, `/metrics`), and (on push to `main`) push the image to GitHub Container Registry as `ghcr.io/<owner>/<repo>:latest`

No passwords are stored in the repository: the registry login uses the built-in `GITHUB_TOKEN`; the student ID and Grafana password come from the local `.env` file (git-ignored).

## 5. Repository layout

```
app/                  Flask application, JSON logging, Prometheus metrics
tests/                automated tests (unittest)
scripts/              traffic generator
monitoring/prometheus prometheus.yml + alert_rules.yml
monitoring/grafana    provisioned data source + dashboard JSON
.github/workflows/    CI/CD pipeline
Dockerfile, docker-compose.yml, requirements.txt, .env.example
docs/                 architecture diagram, screenshots
```
