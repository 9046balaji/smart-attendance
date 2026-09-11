# SmartClass Frontend Revamp — Execution Checklist

Derived from the Surface Plan. Worked top to bottom; each item is done end-to-end
(code + typecheck + build) before the next starts.

Legend: `[ ]` todo · `[~]` in progress · `[x]` done

---

## Phase 0 — Tooling

- [x] **T0.1** Add 21st.dev MCP server (`claude mcp add`, `npx @21st-dev/cli init`)
- [x] **T0.2** Fix malformed `.mcp.json` header + persist `API_KEY_21ST` to user env
- [x] **T0.3** 21st MCP tools now load. Searched the catalog; see the Phase 3 note for why its components were not installed.

## Gate status (re-run after every phase)

| Check | Command | Result |
|---|---|---|
| Types | `npm run typecheck` | clean |
| Lint errors | `npx eslint src` | 0 |
| Raw colour literals | same | 813 warnings / 85 files |
| Build | `npm run build` | green |
| **Styles emit CSS** | `npx tsx scripts/verify-styles.ts` | 69 utilities, all present |
| Demo data | `npm run verify:demo-data` | 30/30 |
| Handlers | `npx tsx scripts/verify-handlers.ts` | 35/35 (incl. all 8 logins + 3 DOB formats) |
| Navigation | `npx tsx scripts/verify-navigation.ts` | 32 entries, no route lost |
| Icon scale | `npx tsx scripts/codemod-icon-scale.ts` | 0 oversized remaining |

| **Visual smoke** | `npx playwright test visual-smoke` | 4/4, screenshots in `test-results/visual/` |
| **Role × route audit** | `npx playwright test role-audit` | 4/4 — 128 combinations, 0 blank, 0 shell-destroyed |
| **Read-only skin (T7.6)** | `npx playwright test readonly-skin` | 3/3, incl. the negative case |
| **Control Tower (T7.5)** | `npx playwright test control-tower` | 2/2, incl. the negative case |
| **Full e2e** | `npx playwright test` | **20 passed, 0 failed**, 6 skipped |

### F4 — the e2e suite was rate-limiting itself

Adding five tests took the suite from green to "7 failed", and the failures moved
between runs (6 → 5 → 2 → 7), which looked like flakiness in the new code. It was
not.

Every spec logged in inside every test, so the full suite made 20-30 sign-ins in
a couple of minutes — and the API rate-limits `/auth/token` at
`RATE_LIMIT_LOGIN = "30/minute"`. Past the threshold it returns 429, the login
page never navigates, and the test fails with **"could not sign in"** — the exact
symptom of a real auth bug. Confirmed directly: 40 rapid logins returned
25 × 200 then 15 × 429.

The rate limit is correct and stays. Fixed on the test side:

- `e2e/auth.setup.ts` — a Playwright `setup` project that signs in **once per
  role** and saves storage state; every other project depends on it. Four logins
  for the whole suite instead of one per test.
- `e2e/auth-state.ts` — the shared account list and state paths. A separate
  module because Playwright refuses to let a spec import a test file.
- Removed `waitForLoadState('networkidle')` from the negative assertions. The app
  holds an **open WebSocket**, so the network never goes idle; the wait consumed
  the entire 10s per-test budget and failed as a timeout. Replaced with waiting
  on the page heading, which is both faster and a truer "this route rendered"
  signal.

✅ **Now verified in a browser.** `e2e/visual-smoke.spec.ts` renders and captures login, overview, grievances, devices, students, the command palette, and light theme. Confirmed working: the token system in both themes, `StatStrip`, `StateBlock`, `DetailPanel`, the `MetricCard` compat layer across 9 legacy call sites, and the WebGL fleet cluster.

Note: Playwright's `reuseExistingServer` attaches to a dev server already on :5173, so the captures ran against the **real backend**, not demo fixtures — a stronger test than intended. Run `npm run dev:demo` on a clean port for populated captures.

## Phase 1 — Design tokens (foundation for everything else) ✅

- [x] **T1.1** Single token system in `src/styles/tokens.css` — colour, type, space, radius, elevation, motion, icon scale. Three-state theming.
- [x] **T1.2** Rewrote `tailwind.config.ts` onto the tokens. **Compat layer added** — `text-primary`, `text-muted`, `bg-navy`, `bg/text-success`, `.glass-card`, `.text-gradient`, `animate-*` are live in 6 files and would have silently lost styling.
- [x] **T1.3** Typography — 3 faces, dropped the never-imported DM Sans, body min 14px, tabular numerals
- [x] **T1.4** Designed light mode; accent stepped to `#4F46D6` in light for AA at body size
- [x] **T1.5** ESLint rule for raw colour literals — currently `warn`, **813 violations across 85 files** (the migration debt, now measurable). Flip to `error` when Phase 7 lands.
- [x] **T1.6** *(unplanned)* `utils/theme.ts` — unified `.dark` class + `[data-theme]`; moved theme application to before first paint, fixing a wrong-theme flash on every reload

## Phase 2 — Demo data layer (unblocks every screen) ✅

- [x] **T2.1** MSW installed + `VITE_DEMO_MODE` switch; dynamic import keeps it out of production bundles
- [x] **T2.2** Seeded RNG + frozen clock (`2026-08-28`)
- [x] **T2.3** Foundation — 3 campuses, 12 departments, 6 regulations, 96 courses, 48 sections, calendar
- [x] **T2.4** People — 2,558 students, 180 faculty, 144 accounts, guardians
- [x] **T2.5** Attendance — 1,728 timetable slots, 25,920 sessions, 4,320 rollups, lazy per-session detail, 8,000 recognition events
- [x] **T2.6** Workflow — 640 OD, 180 condonation, 85 grievances (12 breached), 60 appeals, 600 notifications, exams, certificates
- [x] **T2.7** Platform + campus — 64 devices, 5 agents, 2,400 runs, 12,000 audit entries, placement, hostel, library, MOOC, workload, sabbatical
- [x] **T2.8** Student + parent portal data
- [x] **T2.9** ~150 MSW handlers across every endpoint group
- [x] **T2.10** Dev state panel (**Ctrl+Shift+D**) — populated / loading / empty / error / denied + latency
- [x] **T2.11** ~~`scripts/seed_demo.py`~~ — **already exists** as `services/scripts/seed_demo_data.py`, verified against the live schema. Not rewritten. ⚠️ It seeds ~120 students vs the frontend layer's 2,558; extending it needs a running DB to test against.
- [x] **T2.12** *(unplanned)* `scripts/verify-demo-data.ts` (30 checks) and `scripts/verify-handlers.ts` (21 checks). Both caught real bugs: a doubled at-risk tail (30.6% vs the intended 18%) and unguarded `window` access.

## Phase 3 — Component library

> **21st.dev note:** every 21st result is shadcn-based. This is not a shadcn
> codebase, and `shadcn init` rewrites `tailwind.config.ts` + `index.css` with
> its own `--background`/`--primary` names — which would overwrite the Phase 1
> token system. Components were therefore built on our tokens, taking
> TanStack Table (styling-agnostic) for the table. Pinned to **v8**: v9 shipped
> an API rewrite that is still a moving target.

- [x] **T3.1** `PageShell` — header, breadcrumb, actions, summary slot, page transition
- [x] **T3.2** `StatStrip` — replaces the decorative hero medallion with the page's defining number + trend + live state
- [x] **T3.3** `MetricCard` rebuilt — count-up, sparkline, semantic rule, 16px glyph. **Compat layer** maps the legacy `title`/`glow`/`trend`/`loading`/`subtitle` props used by ~40 call sites across 11 files.
- [x] **T3.4** `StateBlock` + `LoadingState`/`ErrorState`/`DeniedState` — 32px icon ceiling, action required
- [x] **T3.5** `StatusPill` — 60+ status strings mapped to 5 tones; brand accent never used for state
- [x] **T3.6** `DataTable` rebuilt — virtualised, sortable, filterable, bulk select, column toggle, CSV. Legacy `columns`/`data` shape preserved for ~20 call sites.
- [x] **T3.7** `DetailPanel` + `DetailPanelAnchor` — list→detail with `layoutId` flight
- [x] **T3.8** `FilterBar` rebuilt — state moved into the URL so filtered views are linkable and survive a refresh; active filters render as removable chips. Old `children`/`onReset` API preserved.
- [x] **T3.9** `CommandPalette` — Ctrl/Cmd+K, fuzzy subsequence match, role-filtered via `canAccess`
- [x] **T3.10** Shared Recharts theme (`chartTheme.ts`) — resolves CSS vars at call time so charts follow the theme toggle
- [x] **T3.11** *(unplanned)* `Sparkline`, `useCountUp`, `utils/motion.ts` (4 tiers + reduced motion), `components/ui/index.ts` barrel

## Phase 4 — Icon + state pass ✅

- [x] **T4.1** `scripts/codemod-icon-scale.ts` — **102 glyphs across 51 files** brought onto the scale. Targets only tags imported from `lucide-react`, so avatars and logo tiles are untouched. Re-run reports 0 remaining.
- [x] **T4.2** `StateBlock` enforces cause + action; adopted in the pilot. Remaining pages adopt it as Phase 7 migrates them.
- [x] **T4.3** `StatStrip` replaces the medallion; adopted in the pilot.
- [x] **T4.4** *(unplanned, critical)* `scripts/verify-styles.ts` — **caught `size-icon-*` emitting no CSS at all.** Tailwind's `size-*` reads `theme.size`, but the config only defined `theme.width`/`height`. Every icon in the new component library was unsized while typecheck, lint and build were all green. Guard now runs after each build.

## Phase 5 — Motion

- [x] **T5.1** `utils/motion.ts` — 4 tiers, shared presets, reduced-motion collapse
- [x] **T5.2** Route transitions — `AnimatePresence mode="wait"` so the old page leaves before the new one enters
- [x] **T5.3** Row→detail `layoutId` flight (`DetailPanel` + `DetailPanelAnchor`), live in the pilot
- [x] **T5.4** KPI count-up (`useCountUp`), tweens from the previous value on refetch
- [x] **T5.5** Filter reflow — `layout="position"` on non-virtualised rows (disabled when virtualised; it fights the virtualiser's absolute positioning)
- [x] **T5.6** `ScanSequence` — three beats (sweep → cascading detection boxes → settle). Ring weight encodes match confidence; low-confidence faces pulse and stay visible longest, because they are the ones needing a human decision. ⚠️ Built but **not yet wired into the scanner page**, and not visually verified.
- [x] **T5.7** CSS 3D card tilt (`useCardTilt` + `.tilt-*`), opts out on touch and reduced motion
- [x] **T5.8** `ExtrudedHeatmap` — height encodes attendance rate alongside colour, pure CSS 3D (no WebGL, ~0KB vs 215KB). Flattens below 640px and under reduced motion, where a rotated grid is unreadable. Additive: the flat `HeatmapCalendar` used by the student portal is untouched.

## Fixes applied (found by re-auditing, not by a failing check)

- [x] **F1** `Devices.tsx` still had **both** the hero medallion and the four hand-rolled KPI cards — an earlier `Edit` failed on a bad `old_string` and only the `FleetView` insert landed. Now properly replaced with `StatStrip` + `FleetView` + `MetricCard`.
- [x] **F3** Header showed **"Dashboard Console" above a page titled "Grievance Desk"** — `PAGE_TITLES` in Header.tsx was a second hardcoded map that had never been updated with the newer routes, and silently fell back to a generic string. Now falls back to the navigation config label; `verify-navigation.ts` asserts every route resolves to a title.
- [x] **F2** Fast Refresh was broken in 3 new files (`Scene3D`, `StatusPill`, `FilterBar`) — each exported plain helpers alongside a component, which disables HMR in exactly the files edited most. Helpers moved to `utils/statusTone.ts` and `hooks/useFilterValues.ts`; unused `sceneCapability` export dropped. **0 warnings now.**

## Phase 6 — WebGL

> **React 19 conflict:** `@react-three/fiber` v9 requires React ≥19; this project
> is on 18.3.1. Upgrading React across 60+ files is a large change unrelated to
> design work, and `--legacy-peer-deps` would install something that breaks at
> runtime. Pinned to the React 18 line: fiber 8.18, three 0.169.
>
> **Bundle budget corrected.** The Surface Plan claimed ≤180KB gzipped per 3D
> chunk. **That is not achievable** — the fleet scene is ~215KB gzipped.
> Dropping drei moved it 223→215; switching from a namespace import to named
> imports moved it not at all. R3F's reconciler references most of three
> regardless, so ~215KB is the floor for *any* R3F scene. Re-baselined to
> **≤220KB gzipped, lazy-loaded, never fetched on a device that gets the
> fallback.** Verified: `three` does not appear in the main bundle.

- [x] **T6.1** `Scene3D` gate — lazy, `Suspense`, and falls back on: no WebGL, `prefers-reduced-motion`, ≤4 CPU cores, `saveData`/2g. Fallback is a required prop, not optional.
- [x] **T6.2** Edge fleet cluster (Devices) — 64 nodes on a Fibonacci lattice, sync links in one draw call, degraded nodes pulse, offline nodes have no link. Fallback is a real status grid, not a placeholder.
- [x] **T6.3** Classroom occupancy (`ClassroomScene` + `ClassroomView`), wired into the Sessions roster drawer. Seats rise front-to-back as recognition resolves; unrecognised faces pulse. Fallback is the same seating plan as a CSS grid. ⚠️ **Not visually verified** — the backend had 0 sessions at capture time, so the drawer could not be opened.

> With two scenes present, Rollup extracted `three` into a shared 790KB chunk and each scene file is now ~2.4KB. Confirmed that chunk is **not** `modulepreload`ed in `index.html` — it is fetched only when a scene mounts.
- [x] **T6.4** Enrolment pose coverage (`PoseDomeScene` + `PoseDomeView`), wired into the Face Registration Wizard.

  **Deliberately not a face mesh.** Nothing in this app does client-side landmark detection — enrolment posts photos and the browser never sees a landmark — so a tracking mesh over the camera feed would show a capability that does not exist. What the wizard genuinely has is a *coverage* problem: it asks for five head orientations, and the student's real question is "which are done, and where do I turn next?". The dome answers both, because a marker's position **is** the instruction. Falls back to a list.

- [x] **T6.5** Service topology graph (`TopologyScene` + `TopologyView`), wired into Agent Ops. Built from the `/api/v1/health` payload the status pills already render — no extra request. Four independent green/red rows become one picture of *where* the break is: a red link to Redis with green edge nodes says "the stream is down, the cameras are fine". Fallback is a grouped dependency list. **1.07 KB gzipped** — it shares the `three` chunk already extracted for the other scenes.

- [x] **T6.6** Login particle atmosphere (`components/auth/ParticleField.tsx`) — **Canvas 2D, not WebGL, on purpose.** Login is the first route an unauthenticated user loads, and pulling the ~206 KB `three` chunk *before anyone can sign in* is the worst place in the app to spend it. A drifting point field with proximity links needs none of it. Respects `prefers-reduced-motion` (renders one static frame — the texture stays, the movement goes), stops on `visibilitychange` so a background tab costs no battery, caps DPR at 2 and caps particle count so the O(n²) link pass cannot run away on a large monitor. Verified the Login chunk is **6.85 KB gzipped with no `three` in it**.

- [x] **T5.6 (was outstanding)** `ScanSequence` is now wired into the scanner — and this needed a **backend change, not a frontend one**. The scan endpoint returned status/name/confidence but **no bounding boxes**, while the detector had them all along and simply dropped them. Drawing invented rectangles over a real classroom photo would tell a teacher "we found this person *here*" when we do not know that, so the fix was to surface what the server already knew: `_face_bbox_xywh()` normalises the detector's `[x1,y1,x2,y2]` into `[x,y,w,h]` image pixels and attaches it to every scan result, returning `None` rather than a guess when no box exists. The overlay renders only for faces the server actually located.

## Phase 7 — Page migration

- [x] **T7.1** Pilot: `GrievanceDesk` migrated — hero medallion → `StatStrip`, hand-rolled KPIs → `MetricCard`, 3 inline states → `StateBlock`, detail pane → `DetailPanel` with row→panel flight. Zero raw hexes, no `font-mono` body.
- [x] **T7.4** Admin nav regrouped into 7 domains (`src/config/navigation.ts`), Sidebar rebuilt on it, `scripts/verify-navigation.ts` proves no route was dropped for any role.
- [x] **T7.2** Decompose the 4 oversized pages — four components extracted, each verified against a functional test.

  | page | before | after | extracted |
  |---|---|---|---|
  | `Sessions` | 1049 | 1019 | `components/NewSessionForm.tsx` |
  | `LeaveOD` | 915 | 854 | `components/LeaveOdKpiRow.tsx` |
  | `Students` | 781 | 749 | `components/StudentKpiRow.tsx` |
  | `StudentPortal` | 839 | 751 | `components/shell/PortalSidebar.tsx` |

  In every case the JSX is unchanged — a move, not a redesign. What changes is that each block's dependencies are now a signature you can read in one place instead of identifiers resolved from an 800-line enclosing scope.

  Two things worth recording:
  - **`renderSidebarNav` was a closure, not a component** — ~100 lines over eight pieces of parent state. A closure re-runs on every parent render, cannot be memoised, and cannot be tested alone. Extracting it surfaced a hidden ninth dependency (`setIsWizardOpen`) that typecheck caught immediately; it is now an explicit `onOpenFaceWizard` prop.
  - **`LeaveOdKpiRow` takes four numbers, not four query objects.** The block reached into `odQuery`, `condonationQuery`, `holidaysQuery` and `condonationItems`, but only for four scalars. Passing whole query objects would have carried loading and error state this row never reads.

### F6 — the e2e suite's own timeout was the root cause of "flakiness"

Several specs passed alone and failed in a full run, repeatedly, across this whole phase. It was never the code under test: `playwright.config.ts` set a **10 s per-test timeout**, and a page here makes several API calls while the backend slows under a multi-minute run. Worse, an exceeded budget surfaces as `Target page, context or browser has been closed` — which reads like a crash, not a timeout, and sent me looking in the wrong place more than once.

Raised to 60 s (expect 15 s). This does not slow passing tests; it only changes how long a genuinely stuck one waits. **Full suite went from intermittent 2–7 failures to 28 passed / 0 failed.**

### F7 — two functional tests had never actually run

- `sessions.spec.ts` — the safety net for the largest page in the app — was gated on `E2E_STAFF_USERNAME`/`E2E_STAFF_PASSWORD`, which were never set. It skipped on every run. Worse, **none of the eight `data-testid` hooks it targeted exist in `Sessions.tsx`**: it was written against an interface that was never built, and the skip hid that completely. Rewritten against the real UI and running by default.
- The student specs were skipped the same way. Both now use the shared session from `auth.setup.ts`.

A skipped test is worse than no test: the suite reports green and the coverage is imaginary.

While rewriting it, two real constraints surfaced that the test now handles honestly rather than failing on: session creation is legitimately **blocked on holidays and during exam freeze**, and a newly created session **does not match the list's default filter** — so the test asserts the create round-trip (verified independently: `POST /api/v1/sessions` returns 201) instead of list membership.
- [x] **T7.3** Student portal sub-routing — `/student/portal/:section`.

  All eleven sections lived in a single `useState`, so a student could not link anyone to a section, could not use the browser's Back button between them, and lost their place on every refresh. The section now comes from the URL. `setActiveSection` keeps its name and signature, so the ~20 existing call sites (including the cross-section jumps from the overview cards) needed no change — it pushes a route instead of setting state. An unrecognised segment falls back to the overview rather than rendering an empty shell.

  Both `/student/portal` and `/student/portal/:section` are registered, so every existing link, bookmark and redirect — `PrivateRoute`'s own `redirectTo` included — keeps working.

  **Characterisation tests were written first** (`e2e/student-portal.spec.ts`), before touching the component, because the route audit only proves a page is not blank and would not have noticed a section silently breaking. Then extended to assert what the refactor is *for*: a section appears in the URL, is deep-linkable, survives a reload, responds to browser Back, and an unknown section degrades safely. **11/11.**

  Two things this surfaced:
  - The student e2e tests had been **silently skipping** all along — they were gated on `E2E_STUDENT_ROLL`/`E2E_STUDENT_DOB` env vars that were never set, so they proved nothing. Now seeded from the database and running by default.
  - The portal has **two disagreeing label sets**: `SECTION_LABELS` in `types.ts` says "Dashboard Overview" and "Marks & Grade Sheets"; the sidebar renders "Dashboard" and "Marks & Syllabus". The tests enumerate the nav from the DOM rather than pick a side. Worth reconciling separately.
- [x] ~~**T7.4** Admin nav regrouping into 6 domains~~ — duplicate of the completed T7.4 above; it landed as **7** domains, which is what `navigation.ts` and `verify-navigation.ts` assert.
- [x] **T7.5** Superadmin Control Tower — `components/overview/ControlTower.tsx`, rendered on Overview for `superadmin` only. Four governance metrics (accounts, audit volume + 24h activity, devices reporting, privileged-role count) from `/auth/users`, `/api/v1/audit`, `/api/v1/devices`, plus accounts-by-role and the five latest changes, each linking to the page that acts on it. Renders **above** the operational Overview rather than replacing it. Fails loudly via `StateBlock` if governance data cannot be read, instead of showing zeros.
- [x] **T7.6** Viewer read-only skin — `hooks/useReadOnly.ts` + `ui/ReadOnlyNotice.tsx` (`ReadOnlyNotice` marker, `WriteGuard` wrapper). Applied to the attendance submit control, which a viewer could previously click for a 403.

  ⚠️ **First attempt was wrong.** The marker was wired into `PageShell` — but only **1 of ~30 pages** uses `PageShell` (the T7.1 pilot), so it reached almost nothing, and the e2e caught it. Read-only is a property of the **session**, not of a page, so it now lives in `Header`, which every route passes through. The `PageShell` change was reverted to avoid double-rendering once T7.7 lands.

  Both are covered by `e2e/readonly-skin.spec.ts`, which asserts the **negative** case too — a writing role must see no marker and no disabled control. A test that only checked the viewer would pass just as happily if the skin applied to everyone.
- [x] **T7.7** Page migration — **complete: 0 hero banners remain in the codebase**
  - **`PageHeader` rebuilt on the tokens, API unchanged** — 23 pages call it, so this migrated all of them in one edit instead of 23 risky hand-edits. Also fixed three real defects in it: the title's *last word* was rendered in `.text-gradient` (so "Grievance Desk" gradient-filled "Desk" — emphasis landed on whichever word happened to be last, which is not information); breadcrumbs used `<a href>`, making every crumb a **full page reload** that discarded SPA state and re-ran every query; and the hardcoded motion delays ignored `prefers-reduced-motion`.
  - **`scripts/codemod-page-header.ts`** — replaced the hand-rolled hero-banner block (gradient GlassCard + two blurred orbs + 40px medallion + decorative status pills) with `<PageHeader/>` across **24 pages**. It *skips* any hero containing its own controls rather than guessing where they belong — 5 were correctly held back.
  - `Summary` and `Timetable` migrated by hand (Timetable's two header buttons moved into `actions`).
  - Raw-colour lint warnings: **856 → 803**.
  - The 5 held-back pages migrated by hand: `Analytics`, `StudentReports`, `Sessions`, `DashboardPage`, `Timetable` — each keeping its real controls in `actions`.
  - **`Analytics` had two dead buttons.** "View ROI Reports" and "AI Prediction" had **no `onClick` at all** — they rendered, invited a click and did nothing. Removed rather than carried forward; a dead control is worse than no control.
  - `StateBlock` adopted for the page-level states that were hand-rolled: `AgentOps` (loading + error), `SectionAttendanceScannerPage` (loading), `StudentAnalytics` and `Compliance` (empty). The empty state on StudentAnalytics now offers **Clear filters**, which it previously did not.
  - **Skeleton loaders were deliberately left alone.** Several student-portal sections use `animate-pulse` placeholders; swapping those for a spinner-based `StateBlock` would be a downgrade, not a migration.
  - Raw-colour lint warnings: **856 → 793**.

### F5 — invented Tailwind classes that emitted no CSS

While migrating I wrote `border-border` and `text-on-accent`. Both compiled, linted and built green while producing **no CSS at all** — the real tokens are `border-line` and `text-accent-text`. This is the same failure class as the original `size-icon-*` bug, and `verify-styles.ts` did **not** catch it: its checker only validated prefixes it already knew about, so a made-up prefix sailed through.

`verify-styles.ts` now has a second pass that works the opposite way — it collects **every** colour-ish utility in source and requires each to exist in the built CSS. Self-tested by deliberately injecting `border-nonsense-token` and confirming a non-zero exit.

That pass immediately found a further real bug: `bg-navy/50`, `bg-success/10`, `bg-warning/15` and `border-success/20` **emit nothing**, because those compat colours are defined as bare `var(--sc-…)` and Tailwind cannot compute an opacity modifier on a bare `var()`. The Timetable loading scrim therefore had *no background*. Replaced with the purpose-built `*-soft` / `*-line` tokens, and exposed the already-existing `--sc-overlay` rgba as a real `bg-overlay` colour.

> Debugging note: the checker's own regex was silently broken — a `` had been written into the file as a literal **backspace character (0x08)**. `JSON.stringify` renders both as `` and terminal `grep` swallowed it, so the regex matched nothing and the guard passed everything. Found by printing match counts rather than trusting the output.

## Phase 8 — Gate ✅

- [x] **T8.1** `tsc --noEmit` clean
- [x] **T8.2** `eslint .` — **0 errors** (856 warnings, all the raw-colour rule from T1.5)
- [x] **T8.3** `vite build` green. Largest chunks gzipped: `dataLoader` 217KB, `react-three-fiber` 206KB, `useStudentAcademicAnalytics` 156KB. `three` confirmed **absent from the main bundle** — fetched only when a scene mounts.
- [x] **T8.4** Playwright e2e passing — `role-audit` **4/4: 128 role/route combinations, 0 blank, 0 shell-destroyed**.

> ⚠️ A run of this gate failed with "could not sign in" for all four roles. That
> was **not** a code regression: the Docker stack had been SIGKILLed (exit 137)
> and the tests were hitting a dead site. Confirmed by curling `/auth/token`
> directly (`admin` → 200, `hod.cse` → 200) after restarting. Check the stack is
> alive before treating an auth failure in this suite as a real defect.

## Raised separately (not design work)

- [x] **S1** ~~`/parent/portal` is unauthenticated~~ — **the original diagnosis was wrong.**
  That route is *correctly* outside `PrivateRoute`: it **is** the guardian login
  page (student ID + phone → OTP), a separate auth realm from the staff/student
  one. Wrapping it in `PrivateRoute` would redirect guardians to the staff login
  and make the portal unreachable. The API is properly protected —
  `get_current_parent_or_staff` scopes a parent to their own student and rejects
  any other `student_id`.

  **The real defect, found while checking:** `ParentPortal.tsx` wrote
  `parent_token` to `localStorage` on successful OTP verification and **nothing
  ever read it** — `api/client.ts` only ever attached `access_token`. So the
  portal switched to its authenticated view and then failed to load any data,
  because the request carried no guardian credential. Fixed:
  - `getParentToken` / `setParentToken` / `clearParentToken` in `api/client.ts`
  - the request interceptor sends the guardian token for `/api/v1/parent/`,
    falling back to a staff token (the API accepts either)
  - `PARENT_PORTAL.LOGIN` added to `PUBLIC_ENDPOINTS` so the OTP exchange is not
    signed with a stale staff token from a shared browser
  - `handleLogout` now clears the token — it previously survived logout, leaving
    the next visitor to that browser with a live guardian session
