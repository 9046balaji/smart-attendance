/**
 * T4.1 — brings oversized Lucide glyphs onto the icon scale.
 *
 * Run: npx tsx scripts/codemod-icon-scale.ts [--write]
 *
 * Only rewrites elements whose tag name was imported from 'lucide-react'.
 * A blind `w-16 h-16` -> `size-icon-state` sweep would also shrink avatars,
 * logo tiles and image placeholders, which legitimately want to be large.
 *
 * Mapping (from the Surface Plan's icon scale, 32px ceiling):
 *   >= w-10  ->  size-icon-state    (32px, empty/error states)
 *      w-8   ->  size-icon-tile     (24px, module tiles)
 *      w-6   ->  size-icon-section  (20px, card + section headers)
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { globSync } from 'node:fs';
import { join } from 'node:path';

const WRITE = process.argv.includes('--write');
const ROOT = join(process.cwd(), 'src');

const files = globSync('**/*.tsx', { cwd: ROOT }).map((f) => join(ROOT, f));

/** Collects icon component names imported from lucide-react in one file. */
function lucideNames(source: string): Set<string> {
  const names = new Set<string>();
  const importRe = /import\s*\{([^}]+)\}\s*from\s*['"]lucide-react['"]/g;
  let match: RegExpExecArray | null;
  while ((match = importRe.exec(source)) !== null) {
    for (const raw of match[1].split(',')) {
      const cleaned = raw.replace(/\btype\b/, '').trim();
      if (!cleaned) continue;
      const alias = cleaned.includes(' as ') ? cleaned.split(' as ')[1] : cleaned;
      const name = alias.trim();
      if (/^[A-Z]/.test(name)) names.add(name);
    }
  }
  return names;
}

function targetClass(size: number): string | null {
  if (size >= 10) return 'size-icon-state';
  if (size === 8) return 'size-icon-tile';
  if (size === 6) return 'size-icon-section';
  return null; // w-4 / w-5 and below are already on scale
}

let filesChanged = 0;
let iconsChanged = 0;
const report: string[] = [];

for (const file of files) {
  const source = readFileSync(file, 'utf8');
  const icons = lucideNames(source);
  if (icons.size === 0) continue;

  let output = source;
  let fileCount = 0;

  // Match a JSX opening tag for a known Lucide component, non-greedily up to
  // its close, so we only touch attributes belonging to that element.
  const tagRe = new RegExp(`<(${[...icons].join('|')})\\b([^>]*?)/?>`, 'g');

  output = output.replace(tagRe, (whole, tag: string, attrs: string) => {
    // Matches `w-10 h-10`, `h-10 w-10`, and the `w-3.5` decimal form.
    const pairRe = /\b([wh])-(\d+(?:\.\d+)?)\s+\1?[wh]-(\d+(?:\.\d+)?)\b/;
    const pair = pairRe.exec(attrs);
    if (!pair) return whole;

    const first = Number(pair[2]);
    const second = Number(pair[3]);
    // Only square glyphs — a non-square pair is deliberate and left alone.
    if (first !== second) return whole;

    const replacement = targetClass(first);
    if (!replacement) return whole;

    fileCount += 1;
    report.push(`  ${tag}: w-${first} h-${second} -> ${replacement}`);
    return whole.replace(pairRe, replacement);
  });

  if (fileCount > 0) {
    filesChanged += 1;
    iconsChanged += fileCount;
    const rel = file.replace(process.cwd(), '').replace(/\\/g, '/');
    console.log(`${rel}  (${fileCount})`);
    if (WRITE) writeFileSync(file, output, 'utf8');
  }
}

console.log(
  `\n${WRITE ? 'Rewrote' : 'Would rewrite'} ${iconsChanged} icons across ${filesChanged} files.`
);
if (!WRITE) console.log('Re-run with --write to apply.');
