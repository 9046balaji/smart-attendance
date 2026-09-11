/**
 * T7.7 — replace the hand-rolled "hero banner" block with <PageHeader/>.
 *
 * 28 pages open with the same ~25-line block: a gradient GlassCard, two blurred
 * colour orbs, a 40px gradient medallion repeating the page's own icon, one or
 * two decorative status pills, then the only two pieces of actual content — an
 * <h1> and a <p>. That block is what StatStrip and PageHeader were built to
 * replace.
 *
 * Doing it by hand across 28 files invites exactly the failure that hit
 * Devices.tsx earlier in this project: an edit silently not applying, and the
 * page left with both the old and new header. A codemod either matches or does
 * not, and reports which.
 *
 * SAFETY: a hero that contains its own controls (<button>, <Link>, onClick) is
 * SKIPPED, not guessed at. Those actions belong in PageHeader's `actions` slot,
 * but deciding which ones and in what order is a judgement call, so those files
 * are listed for manual migration instead of being mangled.
 *
 * Usage:
 *   npx tsx scripts/codemod-page-header.ts          # report only
 *   npx tsx scripts/codemod-page-header.ts --write  # apply
 */

import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.join('src', 'pages');
const WRITE = process.argv.includes('--write');

const HERO_MARKER = /\{\/\*\s*──\s*1\.\s*Hero[^*]*──\s*\*\/\}/;

interface Result {
  file: string;
  status: 'migrated' | 'skipped' | 'no-match';
  reason?: string;
  title?: string;
}

function walk(dir: string, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (entry.name.endsWith('.tsx')) out.push(full);
  }
  return out;
}

/** Find the end index of the GlassCard element that begins at `open`. */
function matchGlassCard(src: string, open: number): number | null {
  let depth = 0;
  let i = open;
  while (i < src.length) {
    const nextOpen = src.indexOf('<GlassCard', i);
    const nextClose = src.indexOf('</GlassCard>', i);
    if (nextClose === -1) return null;
    if (nextOpen !== -1 && nextOpen < nextClose) {
      depth += 1;
      i = nextOpen + 10;
    } else {
      depth -= 1;
      i = nextClose + 12;
      if (depth === 0) return i;
    }
  }
  return null;
}

/** Pull the literal text out of the first <h1>…</h1> in a fragment. */
function extractTitle(block: string): string | null {
  const m = block.match(/<h1[^>]*>([\s\S]*?)<\/h1>/);
  if (!m) return null;
  const inner = m[1].trim();
  // Only accept plain text. An h1 containing expressions or elements is not
  // something to flatten into a string prop.
  if (/[<{]/.test(inner)) return null;
  return inner.replace(/\s+/g, ' ');
}

function extractSubtitle(block: string): string | null {
  const h1End = block.indexOf('</h1>');
  if (h1End === -1) return null;
  const after = block.slice(h1End);
  const m = after.match(/<p[^>]*>([\s\S]*?)<\/p>/);
  if (!m) return null;
  const inner = m[1].trim();
  if (/[<{]/.test(inner)) return null;
  return inner.replace(/\s+/g, ' ');
}

/** JSX string attribute — escape the quote and any brace-looking content. */
function attr(value: string): string {
  if (value.includes('"') || value.includes('{') || value.includes('}')) {
    return `{${JSON.stringify(value)}}`;
  }
  return `"${value}"`;
}

const results: Result[] = [];

for (const file of walk(ROOT)) {
  const src = fs.readFileSync(file, 'utf8');
  const marker = src.match(HERO_MARKER);
  if (!marker || marker.index === undefined) continue;

  const cardOpen = src.indexOf('<GlassCard', marker.index);
  if (cardOpen === -1 || cardOpen - marker.index > 200) {
    results.push({ file, status: 'no-match', reason: 'no GlassCard directly after the marker' });
    continue;
  }
  const cardEnd = matchGlassCard(src, cardOpen);
  if (cardEnd === null) {
    results.push({ file, status: 'no-match', reason: 'unbalanced GlassCard' });
    continue;
  }

  const block = src.slice(cardOpen, cardEnd);

  if (/<button|onClick=|<Link\b/.test(block)) {
    results.push({ file, status: 'skipped', reason: 'hero contains its own controls — migrate by hand into PageHeader `actions`' });
    continue;
  }

  const title = extractTitle(block);
  if (!title) {
    results.push({ file, status: 'skipped', reason: 'h1 is not plain text' });
    continue;
  }
  const subtitle = extractSubtitle(block);

  const replacement =
    `{/* T7.7 — hero medallion block replaced by PageHeader. The gradient card,\n` +
    `          blurred colour orbs and 40px icon tile carried no information. */}\n` +
    `      <PageHeader\n` +
    `        title=${attr(title)}\n` +
    (subtitle ? `        subtitle=${attr(subtitle)}\n` : '') +
    `      />`;

  let next = src.slice(0, marker.index) + replacement + src.slice(cardEnd);

  if (!/import PageHeader from '@\/components\/ui\/PageHeader'/.test(next)) {
    // Anchor on any existing @/components import so the new line lands in the
    // import block rather than above the file docstring.
    const anchor = next.match(/^import .*from '@\/components\/.*';?$/m);
    if (!anchor || anchor.index === undefined) {
      results.push({ file, status: 'skipped', reason: 'no @/components import to anchor the new import onto' });
      continue;
    }
    const insertAt = anchor.index + anchor[0].length;
    next = next.slice(0, insertAt) + `\nimport PageHeader from '@/components/ui/PageHeader';` + next.slice(insertAt);
  }

  if (WRITE) fs.writeFileSync(file, next, 'utf8');
  results.push({ file, status: 'migrated', title });
}

const migrated = results.filter((r) => r.status === 'migrated');
const skipped = results.filter((r) => r.status !== 'migrated');

console.log(`${WRITE ? 'Migrated' : 'Would migrate'} ${migrated.length} page(s):`);
for (const r of migrated) console.log(`  ${r.file}  ->  "${r.title}"`);

if (skipped.length) {
  console.log(`\nSkipped ${skipped.length} (need a human):`);
  for (const r of skipped) console.log(`  ${r.file}\n      ${r.reason}`);
}

if (!WRITE) console.log('\nDry run. Re-run with --write to apply.');
