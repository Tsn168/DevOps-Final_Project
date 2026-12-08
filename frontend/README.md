# Frontend: Web Dashboard

React + Vite + TypeScript dashboard for the Autonomous Trading Bot. Frontend lead: **Taingchhay**. Each page is built by the owner of its backend service (see the root README §3.7).

## Quick start

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

In dev, `/api/market/*` is proxied directly to the Market Data Service at `http://localhost:8000`, and other `/api/*` requests go through the API gateway at `http://localhost:8080`. Start the Market Data Service for the Market page; start the full backend (for example, `docker compose up` from the repo root) for the other services. Set `VITE_MARKETDATA_URL` or `VITE_GATEWAY_URL` to use different addresses. If a backend isn't running, its page shows an error and the status bar marks that service as unavailable.

| Command                           | What it does                                                             |
| --------------------------------- | ------------------------------------------------------------------------ |
| `npm run dev`                     | Dev server with hot reload                                               |
| `npm run lint`                    | ESLint                                                                   |
| `npm run format` / `format:check` | Prettier write / check                                                   |
| `npm run typecheck`               | `tsc` type check                                                         |
| `npm test`                        | Vitest component tests                                                   |
| `npm run test:coverage`           | Tests + coverage (CI requires ≥ 70 % lines)                              |
| `npm run e2e`                     | Playwright browser tests (first time: `npx playwright install chromium`) |
| `npm run build`                   | Production build into `dist/`                                            |

## Folder layout

```
src/
├── app/                  # shell (Taingchhay): routing, layout, status bar, API client
│   ├── api/              # one typed client module per service, all via /api/...
│   ├── routes.tsx        # ← register your page here
│   ├── Layout.tsx        # sidebar + status bar
│   └── queryClient.ts    # TanStack Query defaults (polls every 5 s)
├── components/           # shared UI: DataTable, StatCard, ChartWrapper, form fields, states
├── pages/<page>/         # one folder per page, owned by its service owner
└── test/                 # test setup + helpers (renderWithProviders, mockApi)
tests/e2e/                # Playwright tests
```

## How to add (or build) your page

Your page already has a sidebar link that shows "not built yet". To build it:

0. **Create your folder** `src/pages/<page>/` with `<Name>Page.tsx`, then in `src/app/routes.tsx` replace `notBuilt('<Name>', '<owner>')` with your component.

1. **Check the API client** in `src/app/api/<service>.ts`. The types there are a first draft from the README. Update them to match your service's real OpenAPI contract.
2. **Fetch data with TanStack Query**, never with `useEffect` + `fetch`:
   ```tsx
   const prices = useQuery({
     queryKey: ['market', 'price', symbol],
     queryFn: () => marketApi.getPrice(symbol),
   });
   ```
   Data refreshes every 5 s automatically. Pass `refetchInterval: false` for forms.
3. **Handle loading / error / empty states with `QueryState`**:
   ```tsx
   <QueryState query={prices} isEmpty={(d) => d.length === 0} emptyMessage="No prices yet.">
     {(data) => <DataTable columns={columns} rows={data} rowKey={(r) => r.symbol} />}
   </QueryState>
   ```
4. **Use the shared components** from `@/components` (`DataTable`, `StatCard`, `ChartWrapper`, `TextField`, `SelectField`, `Button`, `PageHeader`, `formatNumber`, `formatDateTime`). If you need something new that others could reuse, add it there.
5. **For writes**, use `useMutation` and validate input before sending. See `src/pages/orders/RiskRulesForm.tsx` for a complete form example.
6. **Write tests in the same PR** (Definition of Done, root README §18):
   - Component test next to your page (`MyPage.test.tsx`). Use `renderWithProviders` and mock the API with `mockApi({ 'GET /api/market/symbols': { body: [...] } })`. See `src/pages/orders/OrdersPage.test.tsx`.
   - One Playwright test in `tests/e2e/<page>.spec.ts`. See `tests/e2e/orders.spec.ts`.

A brand-new page (not one of the six) is the same, except you add a new `{ path, label, element }` entry to `ROUTES` instead of replacing one. The sidebar picks it up automatically.

## Rules

- **Only call the backend through `src/app/api`** (which uses `/api/...` via the gateway). No hard-coded hosts and no direct service URLs.
- **No hard-coded mock data in pages.** Mocks belong in tests only.
- **No inline `<script>` and no external CDNs.** The production CSP (`security-headers.conf`) only allows files served from the dashboard itself.
- Money and quantities come from the API as **decimal strings**. Format them with `formatNumber` and don't do maths on them in the UI.

## Docker

`Dockerfile` builds the app with Node, then serves `dist/` with **unprivileged Nginx** (uid 101, port 8080):

- `nginx.conf`: SPA fallback (deep links work), long cache for hashed `/assets/`, `no-cache` for `index.html`, `/healthz` for the container healthcheck
- `security-headers.conf`: CSP, `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`

```bash
docker build -t atb-frontend .
docker run --rm -p 8081:8080 atb-frontend   # http://localhost:8081
```

E2E against a running stack (Jenkins / staging): `E2E_BASE_URL=http://<gateway> npm run e2e`.
