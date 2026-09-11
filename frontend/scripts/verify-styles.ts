/**
 * Catches Tailwind utilities that compile fine and emit no CSS.
 *
 * This is the worst failure mode in a token migration: `size-icon-state` was
 * used on every icon in the new component library, typechecked, linted and
 * built green — and produced no rule at all, because Tailwind's `size-*` reads
 * `theme.size` while the config only defined `theme.width`/`height`. Nothing
 * fails; the icons just silently render at the wrong size.
 *
 * Run after a build: npx tsx scripts/verify-styles.ts
 */
import { readFileSync, readdirSync } from 'node:fs';
import { globSync } from 'node:fs';
import { join } from 'node:path';

const DIST = join(process.cwd(), 'dist', 'assets');
const SRC = join(process.cwd(), 'src');

let cssFiles: string[];
try {
  cssFiles = readdirSync(DIST).filter((f) => f.endsWith('.css'));
} catch {
  console.error('No dist/assets found — run `npm run build` first.');
  process.exit(1);
}

const css = cssFiles.map((f) => readFileSync(join(DIST, f), 'utf8')).join('\n');

/**
 * Utility families introduced by the token system. Anything matching these
 * prefixes in source must produce a rule in the built CSS.
 */
const TOKEN_PATTERNS = [
  /\bsize-icon-[a-z]+\b/g,
  /\b(?:bg|text|border|ring|divide)-(?:surface|content|line|accent|ok|attention|critical|info|neutral)(?:-[a-z0-9]+)?\b/g,
  /\brounded-(?:control|card|modal|pill)\b/g,
  /\bshadow-e[1-4]\b/g,
  // Spacing: capture the whole utility (`gap-x-s8`), not a `x-s8` fragment.
  /\b(?:p|m|gap|space)(?:-[xytrbl])?-s(?:1|2|3|4|6|8|12)\b/g,
  /\bduration-(?:micro|transition|entrance)\b/g,
  /\bfont-(?:display|data)\b/g,
  /\bmax-w-(?:page|prose)\b/g,
];

// Collected from source, then checked against the built stylesheet.
const used = new Set<string>();
for (const rel of globSync('**/*.{ts,tsx}', { cwd: SRC })) {
  const source = readFileSync(join(SRC, rel), 'utf8');
  for (const pattern of TOKEN_PATTERNS) {
    for (const match of source.matchAll(pattern)) used.add(match[0]);
  }
}

/**
 * A utility can appear either bare (`.bg-surface`) or behind an escaped
 * variant (`hover:bg-accent-hover` compiles to `.hover\:bg-accent-hover`), so
 * both forms count as present. Checking only the bare form reports every
 * hover-only and breakpoint-only utility as missing.
 */
function isPresent(utility: string): boolean {
  return css.includes(`.${utility}`) || css.includes(`\\:${utility}`);
}

const missing = [...used].filter((utility) => !isPresent(utility)).sort();

/**
 * Second pass: catch INVENTED utilities.
 *
 * The list above only validates prefixes it already knows about, so a made-up
 * name slips straight through — `border-border` and `text-on-accent` both
 * compiled, linted and built green while emitting no CSS at all, because
 * neither `border` nor `on` is a token family the patterns look for. The real
 * names are `border-line` and `text-accent-text`.
 *
 * This pass takes the opposite approach: collect every colour-ish utility in
 * source and require that it exists in the output. Tailwind emits any class it
 * recognises — including its own palette (`text-slate-400`) and every token
 * family — so anything left over is a name nobody defined.
 */
const COLOURISH = /\b(?:bg|text|border|ring|divide|fill|stroke)-[a-z][a-z0-9]*(?:-[a-z0-9]+){0,2}\b/g;

// Utilities that legitimately produce no standalone rule.
const NOT_A_COLOUR = new Set([
  'border-0', 'border-2', 'border-4', 'border-b', 'border-t', 'border-l', 'border-r',
  'border-x', 'border-y', 'border-solid', 'border-dashed', 'border-none', 'border-collapse',
  'border-separate', 'border-spacing', 'text-xs', 'text-sm', 'text-base', 'text-lg',
  'text-xl', 'text-2xl', 'text-3xl', 'text-4xl', 'text-5xl', 'text-2xs', 'text-left',
  'text-center', 'text-right', 'text-justify', 'text-wrap', 'text-nowrap', 'text-balance',
  'text-ellipsis', 'text-clip', 'bg-none', 'bg-cover', 'bg-contain', 'bg-center',
  'bg-no-repeat', 'bg-gradient-to-r', 'bg-gradient-to-l', 'bg-gradient-to-t',
  'bg-gradient-to-b', 'bg-gradient-to-br', 'bg-gradient-to-tr', 'bg-clip-text',
  'fill-none', 'fill-current', 'stroke-current', 'stroke-1', 'stroke-2',
  'divide-y', 'divide-x', 'ring-0', 'ring-1', 'ring-2', 'ring-inset',
  // Real CSS properties / SVG attributes that appear inside style strings and
  // inline SVG, never as a className.
  'border-radius', 'border-color', 'border-width', 'border-style',
  'text-anchor', 'text-align', 'text-decoration', 'text-transform',
  'text-overflow', 'text-shadow', 'bg-color', 'fill-opacity', 'stroke-width',
  'stroke-linecap', 'stroke-linejoin', 'stroke-dasharray', 'stroke-opacity',
]);

/**
 * As isPresent, but also accepts an opacity modifier. `bg-success/10` compiles
 * to `.bg-success\/10`, so checking only for a bare `.bg-success` reports every
 * opacity-modified utility as invented — which it is not.
 */
function isPresentWithSuffix(utility: string): boolean {
  return isPresent(utility) || css.includes(`.${utility}\/`) || css.includes(`\:${utility}\/`);
}

const invented = new Set<string>();
for (const rel of globSync('**/*.{ts,tsx}', { cwd: SRC })) {
  const source = readFileSync(join(SRC, rel), 'utf8');
  for (const match of source.matchAll(COLOURISH)) {
    const utility = match[0];
    if (NOT_A_COLOUR.has(utility)) continue;
    // Arbitrary values (`bg-[#0a0f1e]`) and opacity suffixes are handled by
    // Tailwind's JIT and may legitimately not match a plain class selector.
    if (utility.includes('[')) continue;
    if (!isPresentWithSuffix(utility)) invented.add(utility);
  }
}

console.log(`Checked ${used.size} token utilities against ${cssFiles.length} stylesheet(s).`);

if (missing.length > 0) {
  console.log('\nUtilities used in source but ABSENT from the built CSS:');
  for (const utility of missing) console.log(`  ${utility}`);
  console.log(
    '\nThese render as no-ops. Usually a missing key in tailwind.config.ts ' +
    '(e.g. `size-*` needs theme.size, not theme.width).'
  );
  process.exit(1);
}

if (invented.size > 0) {
  console.log(`\nColour utilities used in source that emit NO CSS (${invented.size}):`);
  for (const utility of [...invented].sort()) console.log(`  ${utility}`);
  console.log(
    '\nThese are almost always invented names. Check the real token in ' +
    'tailwind.config.ts / src/styles/tokens.css (e.g. `border-line`, not ' +
    '`border-border`; `text-accent-text`, not `text-on-accent`).'
  );
  process.exit(1);
}

console.log('All token utilities emit CSS.');
console.log('No invented colour utilities.');
