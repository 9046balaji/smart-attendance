/**
 * Parse ACSE Timetable Excel file
 * This script extracts timetable data from the ACSE timetable Excel file
 */

import * as XLSX from 'xlsx';
import { readFileSync, writeFileSync, existsSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

// Read the Excel file
const filePath = join(__dirname, '..', 'ACSE TIMETABLE (V10)-  W.e.f 05-03-2026.xlsx');

console.log('Reading Excel file:', filePath);

if (!existsSync(filePath)) {
  console.error('File not found:', filePath);
  process.exit(1);
}

const workbook = XLSX.readFile(filePath);
console.log('\n=== Sheet Names ===');
console.log(workbook.SheetNames);

// Parse each sheet
const parsedData = [];

workbook.SheetNames.forEach(sheetName => {
  console.log(`\n--- Processing Sheet: ${sheetName} ---`);
  
  const sheet = workbook.Sheets[sheetName];
  const jsonData = XLSX.utils.sheet_to_json(sheet, { header: 1 });
  
  console.log('Sheet dimensions:', sheet['!ref']);
  console.log('First 5 rows:');
  jsonData.slice(0, 5).forEach((row, idx) => {
    console.log(`Row ${idx}:`, row.slice(0, 8)); // Show first 8 columns
  });
  
  // Parse sheet name to extract department, year, section
  // Expected format: "CS-1-A" or "AI 2 B" or similar
  const sheetParts = sheetName.replace(/[^A-Z0-9]/gi, '-').split('-').filter(Boolean);
  
  if (sheetParts.length >= 3) {
    const department = sheetParts[0].toUpperCase();
    const year = parseInt(sheetParts[1]);
    const section = sheetParts[2].toUpperCase();
    
    console.log(`Parsed: Department=${department}, Year=${year}, Section=${section}`);
  } else {
    console.log(`Warning: Could not parse sheet name format: ${sheetName}`);
  }
});

// Save parsed data to JSON for reference
const outputPath = join(__dirname, '..', 'acse_timetable_parsed.json');
console.log('\n=== Saving parsed data to:', outputPath, '===');

// For now, just log the structure
// In production, you would parse the actual timetable data from each sheet

console.log('\n=== Done ===');
