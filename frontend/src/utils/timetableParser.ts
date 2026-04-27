import * as XLSX from 'xlsx';
import type { TimetableSlotApi } from '@/hooks/useTimetable';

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

// Day mapping
const DAY_MAP: Record<string, number> = {
  'MON': 1,
  'MONDAY': 1,
  'TUE': 2,
  'TUESDAY': 2,
  'WED': 3,
  'WEDNESDAY': 3,
  'THU': 4,
  'THURSDAY': 4,
  'FRI': 5,
  'FRIDAY': 5,
  'SAT': 6,
  'SATURDAY': 6,
};

// Time slot mapping (adjust based on your institution's schedule)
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

/**
 * Parse Excel timetable file
 * Expects sheets named like "CS-1-A", "AI-2-B", etc.
 */
export const parseTimetableExcel = async (file: File): Promise<ParsedSlot[]> => {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    
    reader.onload = (e) => {
      try {
        const data = e.target?.result;
        const workbook = XLSX.read(data, { type: 'binary' });
        const allSlots: ParsedSlot[] = [];
        
        // Process each sheet
        workbook.SheetNames.forEach((sheetName) => {
          const sheet = workbook.Sheets[sheetName];
          const jsonData = XLSX.utils.sheet_to_json<(string | number | undefined)[]>(sheet, { header: 1 });
          
          // Parse sheet name to extract department, year, section
          // Expected format: "CS-1-A" or "AI 2 B" or similar
          const sheetParts = sheetName.replace(/[^A-Z0-9]/gi, '-').split('-').filter(Boolean);
          
          if (sheetParts.length < 3) {
            console.warn(`Skipping sheet ${sheetName}: invalid format`);
            return;
          }
          
          const department = sheetParts[0].toUpperCase();
          const year = parseInt(sheetParts[1]);
          const section = sheetParts[2].toUpperCase();
          
          // Parse the timetable grid
          // Assuming first row has days, first column has time slots
          const slots = parseSheetData(jsonData, department, year, section);
          allSlots.push(...slots);
        });
        
        resolve(allSlots);
      } catch (error) {
        reject(error);
      }
    };
    
    reader.onerror = () => reject(new Error('Failed to read file'));
    reader.readAsBinaryString(file);
  });
};

/**
 * Parse individual sheet data
 */
const parseSheetData = (
  data: (string | number | undefined)[][],
  department: string,
  year: number,
  section: string
): ParsedSlot[] => {
  const slots: ParsedSlot[] = [];
  
  if (data.length < 2) return slots;
  
  // Find header row (contains days)
  let headerRowIndex = -1;
  for (let i = 0; i < Math.min(5, data.length); i++) {
    const row = data[i];
    const rowStr = row.join('').toUpperCase();
    if (rowStr.includes('MON') || rowStr.includes('MONDAY')) {
      headerRowIndex = i;
      break;
    }
  }
  
  if (headerRowIndex === -1) {
    console.warn(`No header row found for ${department}-${year}-${section}`);
    return slots;
  }
  
  const headerRow = data[headerRowIndex];
  const dayColumns: { col: number; day: number }[] = [];
  
  // Map columns to days
  headerRow.forEach((cell, colIndex) => {
    if (!cell) return;
    const cellStr = String(cell).toUpperCase().trim();
    const dayNum = DAY_MAP[cellStr] || DAY_MAP[cellStr.substring(0, 3)];
    if (dayNum) {
      dayColumns.push({ col: colIndex, day: dayNum });
    }
  });
  
  // Parse data rows (time slots)
  for (let rowIndex = headerRowIndex + 1; rowIndex < data.length; rowIndex++) {
    const row = data[rowIndex];
    if (!row || row.length === 0) continue;
    
    // First column usually contains time or period number
    const timeCell = String(row[0] || '').trim();
    if (!timeCell) continue;
    
    // Try to extract period number or time
    let period: number | undefined;
    let startTime: string;
    let endTime: string;
    
    // Check if it's a period number
    const periodMatch = timeCell.match(/(\d+)/);
    if (periodMatch) {
      period = parseInt(periodMatch[1]);
      const timeSlot = TIME_SLOTS[period];
      if (timeSlot) {
        startTime = timeSlot.start;
        endTime = timeSlot.end;
      } else {
        // Default fallback
        startTime = '09:00:00';
        endTime = '10:00:00';
      }
    } else {
      // Try to parse time directly
      const timeMatch = timeCell.match(/(\d{1,2}):?(\d{2})/);
      if (timeMatch) {
        const hour = timeMatch[1].padStart(2, '0');
        const minute = timeMatch[2];
        startTime = `${hour}:${minute}:00`;
        endTime = `${hour}:50:00`; // Assume 50-minute slots
      } else {
        continue; // Skip invalid rows
      }
    }
    
    // Parse each day column
    dayColumns.forEach(({ col, day }) => {
      const cell = row[col];
      if (!cell) return;
      
      const cellStr = String(cell).trim();
      if (!cellStr || cellStr === '-' || cellStr.toLowerCase() === 'break') return;
      
      // Parse subject info
      // Expected formats: "SUBJECT_CODE", "SUBJECT_CODE - Subject Name", "Subject Name (LAB)"
      const isLab = /\b(lab|practical|prac)\b/i.test(cellStr);
      
      let subjectCode = cellStr;
      let subjectName: string | undefined;
      let roomId = 'TBD';
      let facultyName: string | undefined;
      
      // Try to extract subject code and name
      const dashSplit = cellStr.split('-').map(s => s.trim());
      if (dashSplit.length >= 2) {
        subjectCode = dashSplit[0];
        subjectName = dashSplit[1];
      }
      
      // Extract room if present (e.g., "SUBJECT - Name [ROOM101]")
      const roomMatch = cellStr.match(/\[([^\]]+)\]/);
      if (roomMatch) {
        roomId = roomMatch[1];
      }
      
      // Extract faculty if present (e.g., "SUBJECT - Name (Dr. Smith)")
      const facultyMatch = cellStr.match(/\(([^)]+)\)/);
      if (facultyMatch && !isLab) {
        facultyName = facultyMatch[1];
      }
      
      slots.push({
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
    });
  }
  
  return slots;
};

/**
 * Convert parsed slots to API format
 */
export const convertToApiFormat = (slots: ParsedSlot[]): Omit<TimetableSlotApi, 'id'>[] => {
  return slots.map(slot => ({
    department: slot.department,
    year: slot.year,
    section: slot.section,
    day_of_week: slot.day_of_week,
    period: slot.period,
    start_time: slot.start_time,
    end_time: slot.end_time,
    subject_code: slot.subject_code,
    subject_name: slot.subject_name,
    room_id: slot.room_id,
    faculty_name: slot.faculty_name,
    is_lab: slot.is_lab,
    effective_from: new Date().toISOString().split('T')[0],
  }));
};
