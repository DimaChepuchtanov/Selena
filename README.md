# Selena Znaju

Django + React storefront with PostgreSQL, orders, delivery and messenger integrations.

## Repository layout

- `backend/` — Django project, domain applications, migrations, tests and Python requirements.
- `frontend/` — React/Vite application, assets and frontend tests.
- `docker/` — development/production Dockerfiles, PostgreSQL initialization, Nginx and deployment templates.
- `docs/` — development, deployment and acceptance documentation.
- `.github/workflows/` — automated checks.

Root Compose manifests, `.dockerignore` and `.env.example` intentionally remain at the repository root: existing commands, Compose project naming, build context and persistent volume names are preserved.

## Development

Copy `.env.example` to `.env`, configure required values, then run from the repository root:

```sh
docker compose up -d --build
docker compose exec web python manage.py check
```

Django commands outside Docker must be run from `backend/`; keep the local `.env` at the repository root. See [development guide](docs/DOCKER.md), [frontend](docs/frontend.md), and [VPS deployment](docs/deployment/README-VPS.md). Do not use `docker compose down -v` on any database you intend to retain.
