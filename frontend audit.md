PHASE 1 — FRONTEND AUDIT
Evidence base for status labels (not guesswork):

npx tsc --noEmit → 4 errors (3 in MarkAppeal.tsx, 1 in OverviewSection.tsx)
npx eslint . → clean, 0 findings
vite build → succeeds (Docker image built)
Live cross-reference: all 153 declared endpoints checked against the running API's /openapi.json (165 routes) + authenticated curl probes → 53 endpoints return 404
Test coverage: no unit tests exist; only 4 Playwright e2e specs (auth, sessions, override, routing)
Legend: ✅ Working = integrations resolve + builds/lints clean · ⚠️ Partial = some endpoints 404 or degraded logic · ❌ Broken = all endpoints 404 or compile errors · 🔲 Untested = structurally sound, zero test/runtime verification

1.1 Application Root — src/
File	Role & Responsibility	Features / Sub-features	Backend Integration	Status
main.tsx (11)	React 18 entry	createRoot, StrictMode	none	✅ Working
App.tsx (424)	Router + providers	40 lazy routes, QueryClient (30s stale, retry 1), global toast on error, AuthListener for auth:logout, dev-bypass session (DEV-only, tree-shaken)	indirect	⚠️ Partial — 🔴 Critical Security Issue: /parent/portal (L214) has no PrivateRoute wrapper; every other route is guarded
index.css (126)	Tailwind layers, glass theme tokens	—	none	🔲 Untested
dataLoader.ts (169)	Parses bundled enrollment CSV → hierarchy	buildHierarchy, loadEnrollment	none — local file, not API	⚠️ Partial
vite-env.d.ts (2)	Vite type shims	—	none	✅ Working
1.2 API Layer — src/api/
File	Role & Responsibility	Features / Sub-features	Backend Integration	Status
client.ts (222)	Axios singleton + auth pipeline	Bearer injection w/ public-endpoint skip; dual 401 refresh paths (student → /student/refresh, staff → /auth/refresh); concurrent-refresh queue (failedQueue); downloadFile (blob), uploadFile (progress); typedApi wrapper	all	✅ Working — verified live (revocation + rotation)
endpoints.ts (216)	Central endpoint registry	153 paths, 24 groups	—	❌ Broken — 53 of 153 paths (35%) have no backend route
baseUrl.ts (12)	Resolves VITE_API_URL, falls back to window.location.origin	—	—	✅ Working
agentApi.ts (60)	AI agent ops client	agent invoke/status	/api/v1/agents/*	🔲 Untested
Adapters — src/api/adapters/
File	Role	Features	Integration	Status
studentAdapter.ts (417)	Largest adapter — normalises entire student portal payload	adaptStudentAuthUser, marks/results/backlogs/fees/hall-ticket/chat types	student portal	✅ Working — verified live (11 endpoints 200)
attendanceAdapter.ts (90)	Event/alert/paginated normalisation	adaptAttendanceEvents, adaptAttendanceAlerts	attendance	✅ Working
userAdapter.ts (81)	Auth payload normalisation	adaptAccessToken, adaptAuthUser	auth	✅ Working
sessionAdapter.ts (38)	Session shape normalisation	adaptSession(s)	sessions	✅ Working
utils.ts (88)	Null-safe coercion primitives	optionalString/Number/Boolean	—	✅ Working
index.ts (5)	Barrel	—	—	✅ Working
1.3 State — src/store/
File	Role	Features / Sub-features	Integration	Status
authStore.ts (231)	Zustand + persist auth store	login (staff), studentLogin (roll+DOB), logout (role-aware URL), token/refresh persistence, hasHydrated	/auth/token, /api/v1/student/login, /auth/me, /api/v1/student/me	✅ Working — verified live end-to-end
uiStore.ts (115)	Theme + sidebar/UI prefs	ThemeMode, collapse state	none	🔲 Untested
1.4 Hooks — src/hooks/ (21 files)
File	Role	Features / Sub-features	Backend Endpoints	Status
useAuth.ts (38)	authStore facade	login/studentLogin/logout	—	✅ Working
useRealtime.ts (71)	"Realtime" dashboard	useRealtimeStats, useRealtimeEvents, useDeviceStatus — 15s polling, not WebSocket	dashboard/stats, attendance/events, devices	✅ Working
useDashboardStats.ts (54)	KPI tiles	useDashboardStats, useAttendanceRates, useActivityFeed	/dashboard/stats, /stats/attendance-rates, /events	✅ Working
useAttendance.ts (82)	Attendance queries	events, alerts, summary + filters	/attendance/*	✅ Working
useSessions.ts (77)	Session lifecycle	create/end/list, cache invalidation	/sessions/*	✅ Working (e2e covered)
useStudents.ts (92)	Student CRUD	list, import, useEnrollFace	/students/*	✅ Working
useCompliance.ts (59)	Compliance queries	review cycles, defaulters, eligibility	/compliance/*	✅ Working
useLeaveOD.ts (107)	OD/condonation	create/list/review (student + staff)	/od-requests, /condonation-requests	⚠️ Partial — VC-decide path 404
useNotifications.ts (151)	Notifications + guardians	list, send, guardian CRUD	/notifications/*, /students/{id}/guardians	✅ Working
useAnalytics.ts (70)	Analytics charts	weekly trend, day-of-week, period, faculty load	/analytics/*	✅ Working
useOverrides.ts (50)	Manual override	create + history	/attendance/override	✅ Working (e2e covered)
useHolidays.ts (97)	Holiday calendar	CRUD, HolidayType	/holidays	✅ Working
useTimetable.ts (48)	Timetable fetch	slot/break types	/timetable	✅ Working
useSchedule.ts (75)	Student daily schedule	useTodaySchedule	/api/v1/student/schedule/today	❌ Broken — endpoint 404
useDevices.ts (23)	Edge device list	—	/devices	✅ Working
useAudit.ts (15)	Audit log query	—	/api/v1/audit	✅ Working (500 fixed this session)
useUsers.ts (16)	User list	—	/auth/users	✅ Working
useSummary.ts (16)	Attendance summary	—	/attendance/summary	✅ Working
useApiHealth.ts (87)	Health poller + banner state	API_HEALTH_QUERY_KEY	/health	✅ Working
useStudentAcademicAnalytics.ts (13)	Academic analytics	—	none — reads bundled dataset	⚠️ Partial
useDebounce.ts (18)	Generic debounce	—	—	✅ Working
1.5 Pages — src/pages/auth/ & common/
File	Role	Features / Sub-features	Endpoints	Status
auth/Login.tsx (537)	Dual staff/student login	Tab switching, DOB dropdown + text modes, face-scan roll prefill, password reveal	/auth/token, /api/v1/student/login	✅ Working — root-cause DOB bug fixed this session; e2e covered
common/Overview.tsx (329)	Landing dashboard	KPI tiles, live feed, device status	dashboard/attendance	✅ Working
common/Attendance.tsx (492)	Attendance explorer	Filters, table, drill-down	/attendance/* + bundled loader	⚠️ Partial — mixes API with local dataset
common/Timetable.tsx (590)	Timetable viewer	Grid, day/week, break rendering	/timetable + sampleTimetableData	⚠️ Partial — falls back to sample data
common/Summary.tsx (310)	Summary rollups	Subject/section aggregation	/attendance/summary	✅ Working
common/Analytics.tsx (503)	Analytics dashboard	4 chart types, filters	/analytics/*	✅ Working
common/StudentAnalytics.tsx (442)	Per-student analytics	Trend, subject breakdown	/analytics/*	⚠️ Partial
common/StudentReports.tsx (899)	Largest common page — report builder	Filters, preview, export	/attendance/report, /export	🔲 Untested
common/NotFound.tsx (13)	404 page	—	—	✅ Working
1.6 Pages — src/pages/staff/
File	Role	Features / Sub-features	Endpoints	Status
Sessions.tsx (924)	Largest staff page — session control	Create/end, holiday override (perm-gated), roster, live count	/sessions/*, /holidays	✅ Working (e2e covered)
LeaveOD.tsx (864)	OD + condonation workflow	Approve/reject, HOD→VC chain, timeline	/od-requests, /condonation-requests	⚠️ Partial — vc-decide 404 breaks final approval step
Notifications.tsx (751)	Notification console	Compose, send, SMS credits, guardian mgmt	/notifications/*	✅ Working
SectionAttendanceScannerPage.tsx (565)	Face-scan attendance page	Camera host, session bind, results	/sections/{id}/attendance/*	🔲 Untested — needs camera hardware
Compliance.tsx (458)	Compliance console	Defaulters, eligibility, fee status, R-grade ledger	/compliance/*	❌ Broken — fee-status + r-grade-ledger both 404
Override.tsx (279)	Manual attendance override	Reason capture, audit trail	/attendance/override	✅ Working (e2e covered)
MarkAppeal.tsx (301)	Internal-marks appeals	List, resolve	/mark-appeals	❌ Broken — 3 TypeScript compile errors (L166 type misuse, L237/238 implicit any index)
1.7 Pages — src/pages/admin/ (20 files)
File	Role	Features	Endpoints	Status
Students.tsx (750)	Student registry	Search/filter, CSV import, face enrolment	/students/*	✅ Working
MOOC.tsx (748)	MOOC credit mgmt	Import, approve, role-gated admin actions	/mooc/*	✅ Working
TimetableAuthor.tsx (419)	Timetable authoring	Slot CRUD, bulk upload, publish	/timetable/slots*	⚠️ Partial — slots/bulk + publish 404
StudentHierarchy.tsx (276)	Dept→Year→Section tree	Drill-down	none — bundled CSV	⚠️ Partial
AgentOps.tsx (264)	AI agent operations	Invoke, monitor, FAISS lock	/agents/*, /faiss/lock-status	❌ Broken — FAISS lock-status 404
Devices.tsx (152)	Edge device registry	Status, last-seen	/devices	✅ Working
Users.tsx (126)	User admin	Role filter/badges	/auth/users	✅ Working
Audit.tsx (110)	Audit log viewer	Debounced search, filters	/api/v1/audit	✅ Working — 500 fixed this session
Unauthorized.tsx (105)	403 page	Role-aware messaging	—	✅ Working
FacultyWorkload.tsx (216)	Workload analytics	Load table, export	/analytics/faculty-load	⚠️ Partial — export 404
ArchivalConsole.tsx (305)	Data archival	Archive, history, table sizes	/system/archive*	❌ Broken — all 3 endpoints 404
CampusConfig.tsx (246)	Multi-campus config	CRUD campuses	/config/campuses	❌ Broken — all 404
CurriculumRegistry.tsx (267)	Curriculum versions	Version CRUD	/curriculum/versions	❌ Broken — all 404
ExamConsole.tsx (292)	Exam seating	Seating plan, invigilators	/exams/*	❌ Broken — all 404
GrievanceDesk.tsx (249)	Grievance workflow	Create/assign/resolve	/grievances*	❌ Broken — all 404
HostelSync.tsx (227)	Hostel outing sync	Logs, anomaly detection (uses geofence)	/hostel/*	❌ Broken — all 404
LibraryGating.tsx (219)	Library access gating	Per-student + bulk	/library/access*	❌ Broken — all 404
PlacementSync.tsx (231)	Placement roster	Verify roster, events	/placement/*	❌ Broken — all 404
SabbaticalRegistry.tsx (307)	Sabbatical + credits	Records, credit ledger	/students/{id}/sabbatical, /credits	❌ Broken — all 404
index.ts (9)	Barrel	—	—	✅ Working
1.8 Pages — src/pages/student/ (26 files incl. components)
File	Role	Features	Endpoints	Status
StudentPortal.tsx (717)	Portal shell	Tab orchestration, section mounting	aggregates portal endpoints	✅ Working — verified live
ParentPortal.tsx (316)	Guardian attendance view	Roll+phone → OTP → report	/parent/login, /parent/student/{id}/*	❌ Broken + 🔴 Critical Security Issue — endpoints 404 and OTP verification fails open: onError accepts hardcoded 123456 and grants access (L71-77). Route is also unguarded.
DashboardPage.tsx (232)	Portal dashboard	Summary widgets	portal	✅ Working
HistoryPage.tsx (221)	Attendance history	Date range, table	/student/attendance	✅ Working
NotificationsPage.tsx (162)	Student notifications	List, read state	/student/notifications	✅ Working
ProfilePage.tsx (358)	Profile + password	Change password (revokes session)	/student/me, /change-password	✅ Working
types.ts (70) / utils.ts (34)	Portal types + normalisers	GRADE_POINTS, normalizeDailyAttendance	—	✅ Working
components/overview/OverviewSection.tsx (216)	Overview widgets	KPI cards	portal	⚠️ Partial — 1 TS error (L53 unused _isLoading)
components/academics/AcademicsSection.tsx (325)	Marks/results	Semester tabs	/student/marks, /results	✅ Working
components/academics/PerformanceSection.tsx (250)	SGPA/CGPA trends	Charts	/student/results	✅ Working
components/academics/AssignmentsTracker.tsx (222)	Assignments/exams	Records	—	🔲 Untested
components/attendance/AttendanceSection.tsx (206)	Attendance view	Subject breakdown	/student/attendance	✅ Working
components/attendance/EligibilityBadge.tsx (16)	Eligibility pill	Threshold colouring	—	✅ Working
components/attendance/DisputeTrackerModal.tsx (242)	Attendance disputes	Raise/track	—	🔲 Untested
components/exams/HallTicketSection.tsx (231)	Hall ticket	Download/gating	/student/hall-ticket	✅ Working
components/finance/FeesSection.tsx (313)	Fees + payment	Ledger, pay (idempotency key)	/student/fees, /fees/pay	✅ Working
components/requests/ODRequestsSection.tsx (316)	Student OD requests	Submit/track	/student/od-requests	✅ Working
components/requests/CertificatesSection.tsx (266)	Certificate requests	Request/track	—	🔲 Untested
components/support/AIAssistantSection.tsx (206)	RAG chat UI	Message thread, hardcoded seed messages	/student-portal/chat	⚠️ Partial — auth fixed this session
components/support/MentorSection.tsx (136)	Mentor contact	Details	/student/mentor	✅ Working
components/support/CircularsSection.tsx (175)	Circulars feed	List/filter	/student/circulars	✅ Working
components/analytics/ProgressAnalyticsModule.tsx (190)	Progress charts	Trends	—	🔲 Untested
components/activities/CoCurricularModule.tsx (378)	Co-curricular records	Activities	—	🔲 Untested
components/widgets/BleCheckInModal.tsx (196)	BLE proximity check-in	Session key, check-in	/student/attendance/check-in	🔲 Untested — needs BLE hardware
components/onboarding/FaceRegistrationWizard.tsx (275)	Face enrolment wizard	Multi-step capture	enrolment	🔲 Untested
components/offline/SyncQueueDrawer.tsx (120)	Offline queue	Pending actions, banner	—	🔲 Untested
components/settings/SettingsHelpModal.tsx (200)	Settings/help	Preferences	—	🔲 Untested
1.9 Components — src/components/
File	Role	Features	Integration	Status
common/PrivateRoute.tsx (47)	Route guard	Role check via ROLE_PAGES, token-role fallback, hydration gate, denial telemetry	—	✅ Working
common/ErrorBoundary.tsx (89)	Crash boundary	Fallback UI	—	✅ Working
common/ApiHealthBanner.tsx (48)	Health banner	Degraded/offline states	/health	✅ Working
common/ApprovalTimeline.tsx (99)	Approval chain viz	Step states	—	✅ Working
common/ReviewWeekBadge.tsx (82)	Review-week indicator	Nav on click	—	✅ Working
layout/AppLayout.tsx (180)	Shell	Sidebar+header+outlet	—	✅ Working
layout/Sidebar.tsx (417)	Role-filtered nav	ROLE_PAGES filtering, collapse	—	✅ Working
layout/Header.tsx (418)	Top bar	Clock, device status, profile, logout	—	✅ Working
camera/SectionAttendanceScanner.tsx (824)	Largest component — live face scan	Camera stream, capture loop, recognise→mark, geofence gate	/sections/{id}/attendance/*	🔲 Untested — hardware-dependent
camera/CameraCapture.tsx (297)	Camera primitive	Stream, snapshot	—	🔲 Untested
features/FaceScanButton.tsx (150)	Face-scan trigger	Recognise → roll number	recognition	⚠️ Partial — hardcoded-DOB auto-submit removed this session
features/AttendanceRow.tsx (88) / ScheduleItem.tsx (90)	Row renderers	Presentational	—	✅ Working
charts/*.tsx (8 files, 1,229)	AttendanceDonut, AttendanceTrend, HeatmapCalendar, LTPBreakdown, RadialGauge, SubjectBar, SubjectBars, WeeklyHeatmap	Recharts wrappers, threshold colouring	props only	🔲 Untested
ui/*.tsx (10 files, 1,075)	Badge, Button, DataTable, Drawer, FilterBar, GlassCard, MetricCard, Modal, PageHeader, Skeleton	Design system; DataTable (255) has sort/paginate	props only	🔲 Untested
analytics/StudentDetailModal.tsx (318)	Student drill-down	Tabs, charts	—	🔲 Untested
reports/StudentReport.tsx (314)	Printable report	Print layout	—	🔲 Untested
timetable/TimetableUploadModal.tsx (224)	Timetable upload	Dropzone, parse, preview	/timetable/upload	❌ Broken — endpoint 404
1.10 Utils, Types, Data, Services
File	Role	Features	Status
utils/geofence.ts (794)	Largest util — VFSTR campus geofencing	3-tier validation (campus polygon → building zone → classroom), Haversine, GPS accuracy cap 30m anti-spoof, optional WiFi BSSID cross-check	🔲 Untested — no test coverage on anti-spoofing logic
utils/roleGuard.ts (66)	Frontend RBAC	canAccess, canViewField, canViewStudentRows, useViewerPIIFilter (masks PII for viewer)	✅ Working
utils/constants.ts (73)	ROLE_PAGES, ROLES, thresholds, VIEWER_BLOCKED_FIELDS	Single source for page-role matrix	✅ Working
utils/jwt.ts (59)	Client JWT decode	decodeTokenRole, isTokenExpired — display/routing only	✅ Working
utils/timetableParser.ts (254)	Excel → API format	parseTimetableExcel	⚠️ Partial — target endpoint 404
utils/reviewWeeks.ts (58)	Review-week calc	getCurrentReviewWeek	✅ Working
utils/telemetry.ts (77)	Event tracking	track, toOpaqueId	/api/v1/audit/frontend-events
utils/formatters.ts (52), number.ts (33), cn.ts (6), roleAccent.ts (51)	Formatting/safe-math/classname/theme helpers	—	✅ Working
types/api.ts (482)	Core API types	40+ interfaces, ATTENDANCE_THRESHOLDS	✅ Working
types/studentAcademic.ts (58), raw-csv.d.ts (5)	Academic + CSV shims	—	✅ Working
data/studentAcademicLoader.ts (504)	Bundled academic dataset parser	—	⚠️ Partial — ships sample data to prod
data/timetableWorkbookLoader.ts (295)	Bundled timetable parser	—	⚠️ Partial
data/sampleAnalyticsData.ts (219), sampleTimetableData.ts (33)	Hardcoded sample datasets	—	⚠️ Partial
services/api.ts (8), services/auth.ts (25)	Thin re-export shims over api/client.ts	—	⚠️ Partial — redundant duplicate layer
scripts/parseTimetableFile.ts (232)	Build-time timetable parser	—	🔲 Untested
1.11 Frontend Config & Infra
File	Role	Status
Dockerfile.prod	Multi-stage build → nginx	✅ Working — image builds & healthy
nginx.conf	Static serve + SPA fallback + API proxy	✅ Working
vite.config.ts, tsconfig.json, tsconfig.node.json	Build/TS config, @/ alias	⚠️ Partial — noUnusedLocals surfaces errors the build doesn't gate on
tailwind.config.ts, postcss.config.js, eslint.config.js	Styling + lint	✅ Working — eslint clean
playwright.config.ts + e2e/*.spec.ts (4)	E2E: auth, sessions, override, routing	⚠️ Partial — ~4 flows covered out of 40 routes
package.json	20 deps / 16 devDeps	⚠️ Partial — no test script; zero unit-test infrastructure
scripts/check-hardcoded-endpoints.js	Guards against inline URLs	✅ Working
Phase 1 Summary
Status	Files	Notes
✅ Working	71	Core attendance, auth, sessions, student portal
⚠️ Partial	28	Sample-data fallbacks, partial 404s, redundant layers
❌ Broken	18	14 pages fully 404; MarkAppeal won't compile; ParentPortal fails open
🔲 Untested	46	Design system, charts, camera/BLE/geofence hardware paths
Two 🔴 Critical Security Issues found in Phase 1: unguarded /parent/portal route, and ParentPortal's fail-open OTP accepting hardcoded 123456.

Phase 1 is complete. Proceeding to Phase 2 — Backend Audit (152 files in services/app, 34 in src/, plus Docker Compose and 12 CI workflows). This is the larger half; I'll extract route/function inventories the same evidence-driven way before writing the tables.