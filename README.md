# Containerizing & Deploying a FastAPI Service with Docker

A production-style guide and reference project demonstrating how to package, harden, run, and deploy a Python FastAPI application using **Docker** and **Docker Compose**.

---

## Container Architecture Overview

This project is structured so the application runs identically in local development and inside a hardened Linux container:

```text
.
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI app (serves API + static UI)
│   └── evaluator.py     # Safe AST expression evaluator
├── static/
│   └── index.html       # Single-file web UI (relative API paths)
├── requirements.txt     # Pinned Python dependencies
├── Dockerfile           # Multi-stage build, non-root user, healthcheck
├── docker-compose.yml   # Resource limits, read-only rootfs, restart policy
└── .dockerignore        # Excludes .git, .venv, caches from build context
```

### Key Containerization Practices Used

1. **Multi-stage `Dockerfile` (`python:3.12-slim`)**
   - **Builder stage**: Creates an isolated virtual environment (`/opt/venv`) and installs `requirements.txt` with `--no-cache-dir`.
   - **Runtime stage**: Copies only `/opt/venv`, `app/`, and `static/` into a clean `python:3.12-slim` image, keeping the final image small and free of build leftovers.
2. **Non-root execution**
   - Runs as `appuser` (UID `10001`, GID `10001`) instead of `root`.
3. **Build context hygiene (`.dockerignore`)**
   - Excludes `.git/`, `.venv/`, `__pycache__/`, and local artifacts so `docker build` stays fast and never leaks local environment files into the image.
4. **Runtime hardening & resource limits (`docker-compose.yml`)**
   - `256M` memory limit (`64M` reservation) and `0.50` CPU limit (`0.10` reservation).
   - `read_only: true` root filesystem with a `tmpfs` mount at `/tmp`.
   - `security_opt: no-new-privileges:true` and `restart: unless-stopped`.
5. **Built-in Healthcheck**
   - Polls `http://127.0.0.1:8000/health` every `30s` (`timeout: 3s`, `retries: 3`, `start_period: 5s`).
   - `APP_RUNTIME=docker` is set in the `Dockerfile` so `/health` reports `"runtime": "docker"` inside containers and `"runtime": "local"` when run directly on a host.

---

## Option 1: Build and Run with Docker Compose (Recommended)

### 1. Build the image and start the container
```bash
docker compose up -d --build
```

### 2. Inspect container status and health
```bash
docker compose ps
docker compose logs -f calculator-api
```

### 3. Verify the running container
```bash
# Health check (reports runtime, container hostname, and uptime)
curl -s http://localhost:8000/health

# Test API endpoint
curl -s -X POST http://localhost:8000/calculate \
  -H "Content-Type: application/json" \
  -d '{"expression": "2 + 3 * (4 - 1)"}'
```
Open **`http://localhost:8000`** in a browser to access the web UI.

### 4. Stop and remove the container
```bash
docker compose down
```

---

## Option 2: Build and Run with Docker CLI Directly

If you want to build and run the image without Docker Compose:

```bash
# Build the image
docker build -t calculator-api:latest .

# Run the container with resource limits and non-root hardening
docker run -d \
  --name calculator-api \
  -p 8000:8000 \
  --memory=256m \
  --cpus=0.50 \
  --read-only \
  --tmpfs /tmp \
  --security-opt no-new-privileges:true \
  --restart unless-stopped \
  calculator-api:latest
```

Useful management commands:
```bash
docker logs -f calculator-api          # Stream logs
docker inspect --format='{{.State.Health.Status}}' calculator-api  # Check health
docker stop calculator-api && docker rm calculator-api             # Stop & remove
```

---

## Deploying to a Remote Docker Host

1. **Copy the project to the server** (or `git clone` from your repository):
   ```bash
   scp -r ./Calculator user@your-server-ip:~/Calculator
   ssh user@your-server-ip
   cd ~/Calculator
   ```

2. **Build and launch in detached mode**:
   ```bash
   docker compose up -d --build
   ```

3. **Verify from the host or over the network**:
   ```bash
   curl -s http://localhost:8000/health
   ```
   If accessing from another machine, ensure port `8000` is allowed by your server firewall (e.g., `ufw allow 8000/tcp`) or place a reverse proxy (Nginx / Caddy / Traefik) in front of port `8000` for HTTPS.

4. **Updating after code changes**:
   ```bash
   git pull
   docker compose up -d --build
   ```

---

## Local Development (Without Docker)

For quick local testing on Windows PowerShell before building a container:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Then open **`http://localhost:8000`** in your browser.
