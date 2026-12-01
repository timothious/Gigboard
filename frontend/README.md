# Gigaboard frontend

React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, React Router, React Hook Form and Zod.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api to http://127.0.0.1:18400 (override with API_URL)
npm run lint && npm run build
npm run gen:api    # regenerate src/lib/api-types.ts from the running dev backend's OpenAPI schema
```

The backend must be running with `DEBUG=true` for the dev proxy and `gen:api`:
`docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d` (repo root).

## Layout

```
src/
  lib/                  API client, query client, formatting, form helpers, generated API types
  components/           shared components; ui/ holds primitives, layout/ the app shell
  pages/<name>/         one folder per page: pages, api.ts (queries and mutations), schema.ts,
                        and components/ used only by that page. Each folder exports through index.ts.
```

Pages are code-split by route. Import shared code from `@/components` and `@/lib`, a page's own code through its `index.ts`.
