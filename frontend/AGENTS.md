# AGENTS.md - VFSTR SmartClass Attendance Frontend

**PROJECT**: SmartClass Attendance System — VFSTR (Vignan's Foundation for Science, Technology & Research), Vadlamudi, Guntur, Andhra Pradesh.

**STACK**: React 18 + Vite + TypeScript + Tailwind CSS v3 + Framer Motion + TanStack Query v5 + Axios + Zustand + Recharts + React Hook Form + Zod + Lucide React + date-fns

## ⚙️ Build & Development Commands

- `npm run dev` - Start Vite dev server with hot reloading
- `npm run build` - Type check and build production bundle
- `npm run lint` - Run ESLint on .ts/.tsx files
- `npm run preview` - Preview production build locally

**Testing**: No test framework configured. To add: Install Vitest/Jest + React Testing Library, add `npm run test` script.

## 🎨 Design System (MANDATORY - Never Deviate)

### Colors
- Background: `#0a0f1e` (darkest), `#0d1530` (base), `#111827` (card bg)
- Glass cards: `background: rgba(255,255,255,0.04)`, `border: 1px solid rgba(255,255,255,0.08)`, `backdrop-filter: blur(20px)`, `border-radius: 16px`
- Primary: `#00d4ff` (electric cyan)
- Secondary: `#7c3aed` (violet)
- Accent: `#003087` (Vignan blue — use as subtle gradient or border tint)
- Success: `#10b981`
- Warning: `#f59e0b`
- Danger: `#ef4444`
- Text: `#f1f5f9` (primary), `#94a3b8` (muted)

### Typography
- Font: "Sora" (headings, 600/700) + "DM Sans" (body, 400/500) — both from Google Fonts

### Import Paths (Use Exactly These)
```
@/api/client → src/api/client.ts
@/api/endpoints → src/api/endpoints.ts
@/store/authStore → src/store/authStore.ts
@/types/api → src/types/api.ts
@/components/ui/* → src/components/ui/
@/components/layout/* → src/components/layout/
@/components/charts/* → src/components/charts/
@/hooks/* → src/hooks/
@/utils/* → src/utils/
```

## 📜 Code Style Guidelines

### TypeScript
- Strict mode: Enabled (`strict: true`, `noUnusedLocals`, `noUnusedParameters`)
- Semicolons: Do not use
- Quotes: Single quotes consistently
- Interfaces: Use for all data structures
- Component return types: Always include explicit return types
- Props interfaces: Extend HTML attributes when appropriate

### React Components
- Function components: Arrow functions with explicit return types
- Refs: Use `forwardRef` when ref support needed
- Display name: Always set `Component.displayName = 'Component'`

### State Management
- Zustand stores: Located in `src/store/` with `useStoreNameStore()` naming pattern
- Persistence: Use `persist` middleware for localStorage when needed
- Auth token: Bearer JWT from localStorage key "access_token"

### Styling
- Tailwind only: No CSS files (utility classes exclusively)
- Glass cards: Use `glass-card` pattern (see Design System)
- Conditional classes: Use `clsx` library
- Custom animations: `'glow-pulse'` and `'fade-in'` available

### API & Data Fetching
- API client: Centralized in `src/api/client.ts`
- Endpoints: Define all routes in `src/api/endpoints.ts` as nested constants
- TanStack Query: Use for server state management
- Base URL: `import.meta.env.VITE_API_URL` (default http://localhost:8000)

### Error Handling
- Type-safe errors: Define error types and shapes
- Async functions: Try/catch with proper propagation
- User feedback: Use `react-hot-toast` for notifications

### Performance
- Code splitting: Vite handles via dynamic imports
- Memoization: Use `useMemo` and `useCallback` when needed

## 🏫 VFSTR Business Rules (Summary)

### Student ID Format
- Pattern: `YY[year]BRXX[roll]` (e.g., `241FA18002`)

### Branch Codes
CS, AI, CY, DS, CB, IT, BM, EE, EC, ME, CH, CE, RA, TT, BT, BI, FT, AG

### R22 Attendance Rules
- ≥75% per subject per session type (L/T/P) = eligible for exams
- 65-74% = conditional (needs HOD condonation)
- <65% = barred

### Review Cycle
Every 4 weeks (Week 4, 8, 12, 15)

### Auth Flow
- Bearer JWT token from localStorage key "access_token"
- Token stored in Zustand authStore with persist middleware
- Auto-refresh on 401 responses

### Environment Variables
- `VITE_API_URL` - Base API URL (default: http://localhost:8000)