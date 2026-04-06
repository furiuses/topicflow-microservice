# TopicFlow Microservices

## Base Run (app + sentiment + sqlite)
```powershell
docker compose up --build -d
docker compose ps
```

Main URLs:
- App: `http://127.0.0.1:5000`
- Sentiment service: `http://127.0.0.1:5001/health`

## Monitoring Stack (OTEL + Prometheus + Grafana)
```powershell
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up --build -d
```

Monitoring URLs:
- App health: `http://127.0.0.1:5000/health`
- App stats: `http://127.0.0.1:5000/stats`
- App metrics: `http://127.0.0.1:5000/metrics`
- Sentiment metrics: `http://127.0.0.1:5001/metrics`
- Prometheus: `http://127.0.0.1:9090`
- Grafana: `http://127.0.0.1:3000` (`admin/admin`)

## Load Balancing Modes

### Active/Active
```powershell
docker compose -f docker-compose.yml -f docker-compose.lb.active-active.yml up --build -d
```

### Active/Passive
```powershell
docker compose -f docker-compose.yml -f docker-compose.lb.active-passive.yml up --build -d
```

Load balancer URL:
- `http://127.0.0.1:5002` (routes sentiment requests)

## Tests
```powershell
py -3.12 -m pip install -r requirements-api.txt -r requirements-dev.txt
pytest -q
```

## CI
CI workflow:
- `.github/workflows/ci.yml`

Pipeline is split into two dependent plans:
- `Plan 1: Build Artifact + Tests`:
  - installs dependencies
  - runs tests
  - validates compose manifests
  - compiles python sources
  - creates and publishes source artifact (`topicflow-source-bundle`)
- `Plan 2: Docker Delivery`:
  - starts only after successful Plan 1
  - downloads artifact from Plan 1
  - builds docker images for app and sentiment services
  - exports images as delivery artifacts (`topicflow-docker-images`)
