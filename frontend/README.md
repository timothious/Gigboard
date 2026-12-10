# Gigboard frontend

React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, React Router, React Hook Form and Zod.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api to http://127.0.0.1:18400 (override with API_URL)
npm run lint && npm run build     # or, from the repo root: make check (also runs the backend)
npm run gen:api    # regenerate src/lib/api-types.ts from the running dev backend's OpenAPI schema
```

The backend must be running with `DEBUG=true` for the dev proxy and `gen:api`:
`docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d` (repo root).

## Layout

```
src/
  lib/                  API client, query client, formatting, form helpers, generated API types
  components/           shared components; ui/ holds primitives, layout/ the app shell, charts/ the bar charts,
                        finance/ the invoice, payment and expense pieces used by several pages (tasks/ and time/
                        are shared the same way)
  pages/<name>/         one folder per page: pages, api.ts (queries and mutations), schema.ts,
                        and components/ used only by that page. Each folder exports through index.ts.
```

Pages are code-split by route. Import shared code from `@/components` and `@/lib`, a page's own code through its `index.ts`.

## Conventions

- Money is a string from the API (never a float); format it with `formatAmount` or `formatMoney`.
- Every mutation refreshes all queries (`lib/query.ts`); a mutation flagged `meta.inline` shows its errors in its own form instead of a toast.
- Tabs that only filter one view pass `panels={false}`; tabs that switch panels use `TabPanel`.
- Calendar items change date through the owning record's normal update route (`pages/calendar/api.ts`); add a type there to make it draggable.
- Amounts shown in another currency come from the server (`?currency=`): never convert on the client.
- Pages must pass the axe-core audit (no violations in light or dark): label every control, keep heading levels in order, and give action columns an accessible header (`DataTable` does this).
