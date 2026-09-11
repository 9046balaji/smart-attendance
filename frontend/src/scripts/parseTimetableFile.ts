/**
 * Standalone script to parse the ACSE TIMETABLE Excel file
 * Run this to see the parsed output and verify the structure
 * 
 * Usage: 
 * 1. Place this in a Node.js environment
 * 2. Run: npx tsx src/scripts/parseTimetableFile.ts
 */

import * as XLSX from 'xlsx';
import * as fs from 'fs';
import * as path from 'path';

const EXCEL_FILE_PATH = path.join(__dirname, '../../ACSE TIMETABLE (V10)-  W.e.f 05-03-2026.xlsx');

// Day mapping
const DAY_MAP: Record<string, number> = {
  'MON': 1, 'MONDAY': 1,
  'TUE': 2, 'TUESDAY': 2,
  'WED': 3, 'WEDNESDAY': 3,
  'THU': 4, 'THURSDAY': 4,
  'FRI': 5, 'FRIDAY': 5,
  'SAT': 6, 'SATURDAY': 6,
};

// Time slot mapping
const TIME_SLOTS: Record<number, { start: string; end: string }> = {
  1: { start: '09:00:00', end: '09:50:00' },
  2: { start: '09:50:00', end: '10:40:00' },
  3: { start: '10:50:00', end: '11:40:00' },
  4: { start: '11:40:00', end: '12:30:00' },
  5: { start: '13:30:00', end: '14:20:00' },
  6: { start: '14:20:00', end: '15:10:00' },
  7: { start: '15:20:00', end: '16:10:00' },
  8: { start: '16:10:00', end: '17:00:00' },
};

interface ParsedSlot {
  department: string;
  year: number;
  section: string;
  day_of_week: number;
  period?: number;
  start_time: string;
  end_time: string;
  subject_code: string;
  subject_name?: string;
  room_id: string;
  faculty_name?: string;
  is_lab: boolean;
}

function parseExcelFile() {
  console.log('📚 Reading Excel file:', EXCEL_FILE_PATH);
  
  if (!fs.existsSync(EXCEL_FILE_PATH)) {
    console.error('❌ File not found:', EXCEL_FILE_PATH);
    return;
  }

  const workbook = XLSX.readFile(EXCEL_FILE_PATH);
  console.log('📄 Found sheets:', workbook.SheetNames.join(', '));
  
  const allSlots: ParsedSlot[] = [];

  workbook.SheetNames.forEach((sheetName) => {
    console.log(`\n🔍 Processing sheet: ${sheetName}`);
    
    const sheet = workbook.Sheets[sheetName];
    const jsonData = XLSX.utils.sheet_to_json<(string | number)[]>(sheet, { header: 1, defval: '' });
    
    // Parse sheet name
    const sheetParts = sheetName.replace(/[^A-Z0-9]/gi, '-').split('-').filter(Boolean);
    
    if (sheetParts.length < 3) {
      console.warn(`⚠️  Skipping sheet ${sheetName}: invalid format (expected: BRANCH-YEAR-SECTION)`);
      return;
    }
    
    const department = sheetParts[0].toUpperCase();
    const year = parseInt(sheetParts[1]);
    const section = sheetParts[2].toUpperCase();
    
    console.log(`   Department: ${department}, Year: ${year}, Section: ${section}`);
    
    // Find header row
    let headerRowIndex = -1;
    for (let i = 0; i < Math.min(10, jsonData.length); i++) {
      const row = jsonData[i];
      const rowStr = row.join('').toUpperCase();
      if (rowStr.includes('MON') || rowStr.includes('MONDAY')) {
        headerRowIndex = i;
        break;
      }
    }
    
    if (headerRowIndex === -1) {
      console.warn(`   ⚠️  No header row found`);
      return;
    }
    
    console.log(`   Header row found at index: ${headerRowIndex}`);
    
    const headerRow = jsonData[headerRowIndex];
    const dayColumns: { col: number; day: number; dayName: string }[] = [];
    
    // Map columns to days
    headerRow.forEach((cell, colIndex) => {
      if (!cell) return;
      const cellStr = String(cell).toUpperCase().trim();
      const dayNum = DAY_MAP[cellStr] || DAY_MAP[cellStr.substring(0, 3)];
      if (dayNum) {
        dayColumns.push({ col: colIndex, day: dayNum, dayName: cellStr });
      }
    });
    
    console.log(`   Day columns:`, dayColumns.map(d => `${d.dayName} (col ${d.col})`).join(', '));
    
    // Parse data rows
    let slotCount = 0;
    for (let rowIndex = headerRowIndex + 1; rowIndex < jsonData.length; rowIndex++) {
      const row = jsonData[rowIndex];
      if (!row || row.length === 0) continue;
      
      const timeCell = String(row[0] || '').trim();
      if (!timeCell) continue;
      
      // Extract period number or time
      let period: number | undefined;
      let startTime: string;
      let endTime: string;
      
      const periodMatch = timeCell.match(/(\d+)/);
      if (periodMatch) {
        period = parseInt(periodMatch[1]);
        const timeSlot = TIME_SLOTS[period];
        if (timeSlot) {
          startTime = timeSlot.start;
          endTime = timeSlot.end;
        } else {
          startTime = '09:00:00';
          endTime = '10:00:00';
        }
      } else {
        const timeMatch = timeCell.match(/(\d{1,2}):?(\d{2})/);
        if (timeMatch) {
          const hour = timeMatch[1].padStart(2, '0');
          const minute = timeMatch[2];
          startTime = `${hour}:${minute}:00`;
          endTime = `${hour}:50:00`;
        } else {
          continue;
        }
      }
      
      // Parse each day column
      dayColumns.forEach(({ col, day }) => {
        const cell = row[col];
        if (!cell) return;
        
        const cellStr = String(cell).trim();
        if (!cellStr || cellStr === '-' || cellStr.toLowerCase() === 'break') return;
        
        const isLab = /\b(lab|practical|prac)\b/i.test(cellStr);
        
        let subjectCode = cellStr;
        let subjectName: string | undefined;
        let roomId = 'TBD';
        let facultyName: string | undefined;
        
        // Extract subject code and name
        const dashSplit = cellStr.split('-').map(s => s.trim());
        if (dashSplit.length >= 2) {
          subjectCode = dashSplit[0];
          subjectName = dashSplit[1];
        }
        
        // Extract room
        const roomMatch = cellStr.match(/\[([^\]]+)\]/);
        if (roomMatch) {
          roomId = roomMatch[1];
        }
        
        // Extract faculty
        const facultyMatch = cellStr.match(/\(([^)]+)\)/);
        if (facultyMatch && !isLab) {
          facultyName = facultyMatch[1];
        }
        
        allSlots.push({
          department,
          year,
          section,
          day_of_week: day,
          period,
          start_time: startTime!,
          end_time: endTime!,
          subject_code: subjectCode,
          subject_name: subjectName,
          room_id: roomId,
          faculty_name: facultyName,
          is_lab: isLab,
        });
        
        slotCount++;
      });
    }
    
    console.log(`   ✅ Parsed ${slotCount} slots from this sheet`);
  });

  console.log(`\n📊 Total slots parsed: ${allSlots.length}`);
  
  // Save to JSON file
  const outputPath = path.join(__dirname, '../../parsed-timetable.json');
  fs.writeFileSync(outputPath, JSON.stringify(allSlots, null, 2));
  console.log(`\n💾 Saved parsed data to: ${outputPath}`);
  
  // Show sample
  console.log('\n📋 Sample slots:');
  allSlots.slice(0, 5).forEach((slot, idx) => {
    console.log(`\n${idx + 1}. ${slot.department}-${slot.year}-${slot.section}`);
    console.log(`   Day: ${slot.day_of_week}, Period: ${slot.period}`);
    console.log(`   Time: ${slot.start_time} - ${slot.end_time}`);
    console.log(`   Subject: ${slot.subject_code}${slot.subject_name ? ` (${slot.subject_name})` : ''}`);
    console.log(`   Room: ${slot.room_id}, Lab: ${slot.is_lab}`);
  });
}

// Run the parser
parseExcelFile();
