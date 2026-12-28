# Frontend

React/Vite storefront and admin UI are in `frontend/`. From the repository root:

```sh
cd frontend
npm ci
npm test
npm run build
```

Run `npm run dev` for local Vite if Django is already running on port 8000, or start the full development stack as described in [DOCKER.md](DOCKER.md). Vite proxies `/api`, `/user`, `/media` to Django; `/static` belongs to the frontend. The production Nginx serves the compiled SPA and proxies Django endpoints. `npm run assets` can copy legacy image assets from `backend/` into `frontend/public/` when needed. The original migration notes are retained in [archive/frontend-migration.md](archive/frontend-migration.md).
