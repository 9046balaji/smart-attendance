/**
 * check-hardcoded-endpoints.js — IMP-05
 *
 * CI script: scans all .ts/.tsx files in src/ for inline hardcoded API URL strings.
 * Fails with exit code 1 if any are found outside of ENDPOINTS constants.
 *
 * Usage:  node scripts/check-hardcoded-endpoints.js
 * or:     npm run lint:endpoints
 */
import { readdirSync, statSync, readFileSync } from 'fs';
import { join } from 'path';

// Pattern to detect hardcoded API calls: api.get('/api, api.post('/api, etc.
const HARDCODED_PATTERN = /api\.(get|post|put|patch|delete)\s*\(\s*['"`]\/api/;

/**
 * Recursively collect all .ts and .tsx files under `dir`.
 */
function collectFiles(dir) {
  const entries = readdirSync(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    if (entry.name === 'node_modules') continue;
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectFiles(full));
    } else if (entry.isFile() && (entry.name.endsWith('.ts') || entry.name.endsWith('.tsx'))) {
      files.push(full);
    }
  }
  return files;
}

const srcDir = join(process.cwd(), 'src');
const files = collectFiles(srcDir);

const violations = [];

for (const file of files) {
  const content = readFileSync(file, 'utf8');
  const lines = content.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    // Skip eslint-disable comments
    if (line.includes('// eslint-disable')) continue;
    if (HARDCODED_PATTERN.test(line)) {
      violations.push(`  ${file}:${i + 1}  →  ${line.trim()}`);
    }
  }
}

if (violations.length > 0) {
  console.error('❌ Found hardcoded API URLs. Use ENDPOINTS constants instead:\n');
  violations.forEach((v) => console.error(v));
  process.exit(1);
} else {
  console.log(`✅ No hardcoded API URLs found. (${files.length} files scanned)`);
  process.exit(0);
}
