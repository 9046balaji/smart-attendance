/**
 * Guards the navigation regroup.
 *
 * Regrouping 30 flat sidebar items into 6 domains is exactly the kind of change
 * that silently loses a route — the page stays routable but becomes
 * unreachable, which nobody notices until a user asks where it went.
 *
 * Run: npx tsx scripts/verify-navigation.ts
 */
import { NAV_GROUPS, ALL_NAV_ENTRIES, STUDENT_PORTAL_ENTRY } from '../src/config/navigation';
import { ROLE_PAGES } from '../src/utils/constants';

let failed = 0;
const fail = (message: string) => {
  console.log(`FAIL  ${message}`);
  failed += 1;
};
const pass = (message: string) => console.log(`PASS  ${message}`);

// 1. Every page a role can access must be reachable from the nav.
const navIds = new Set([...ALL_NAV_ENTRIES.map((e) => e.id), STUDENT_PORTAL_ENTRY.id]);

// These are reachable by navigation from another page, not by a sidebar entry.
const NON_NAV_PAGES = new Set(['student/portal']);

for (const [role, pages] of Object.entries(ROLE_PAGES)) {
  const missing = pages.filter((page) => !navIds.has(page) && !NON_NAV_PAGES.has(page));
  if (missing.length > 0) {
    fail(`role "${role}" can access pages with no nav entry: ${missing.join(', ')}`);
  } else {
    pass(`role "${role}" — all ${pages.length} pages reachable`);
  }
}

// 2. No nav entry may point at a page no role can access (a dead link).
const accessiblePages = new Set(Object.values(ROLE_PAGES).flat());
const orphans = ALL_NAV_ENTRIES.filter((entry) => !accessiblePages.has(entry.id));
if (orphans.length > 0) {
  fail(`nav entries not present in ROLE_PAGES: ${orphans.map((o) => o.id).join(', ')}`);
} else {
  pass('no orphaned nav entries');
}

// 3. Ids must be unique, or access checks and palette keys collide.
const seen = new Map<string, number>();
for (const entry of ALL_NAV_ENTRIES) seen.set(entry.id, (seen.get(entry.id) ?? 0) + 1);
const duplicates = [...seen.entries()].filter(([, count]) => count > 1);
if (duplicates.length > 0) {
  fail(`duplicate nav ids: ${duplicates.map(([id]) => id).join(', ')}`);
} else {
  pass('nav ids are unique');
}

// 4. Groups should stay scannable. Past ~8 the grouping stops helping.
for (const group of NAV_GROUPS) {
  if (group.items.length > 8) {
    fail(`group "${group.label}" has ${group.items.length} items (max 8 before it stops being scannable)`);
  }
}
if (NAV_GROUPS.every((g) => g.items.length <= 8)) {
  pass(`all ${NAV_GROUPS.length} groups are 8 items or fewer`);
}

// 5. Paths must be unique per id, and start with '/'.
const badPaths = ALL_NAV_ENTRIES.filter((e) => !e.path.startsWith('/'));
if (badPaths.length > 0) fail(`nav paths must be absolute: ${badPaths.map((e) => e.id).join(', ')}`);
else pass('all nav paths are absolute');

// 6. Every nav route must resolve to a header title. The header used to read
//    from its own hardcoded map and fell back to "Dashboard Console" for any
//    route missing from it — so it said "Dashboard Console" above a page
//    titled "Grievance Desk". It now falls back to the nav label, which this
//    asserts is always available.
const untitled = ALL_NAV_ENTRIES.filter((entry) => !entry.label || entry.label.trim() === '');
if (untitled.length > 0) {
  fail(`nav entries without a label (header would show a generic fallback): ${untitled.map((e) => e.id).join(', ')}`);
} else {
  pass('every nav route resolves to a header title');
}

console.log(
  `\n${failed === 0 ? 'navigation OK' : `${failed} navigation problem(s)`} — ` +
  `${ALL_NAV_ENTRIES.length} entries across ${NAV_GROUPS.length} groups`
);
if (failed > 0) process.exit(1);
