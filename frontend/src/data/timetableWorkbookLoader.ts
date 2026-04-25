import * as XLSX from 'xlsx';

import type { TimetableBreakApi, TimetableSlotApi } from '@/hooks/useTimetable';

import timetableWorkbookUrl from '../../timetable_acse.xlsx?url';

interface BundledTimetableDataset {
  slots: TimetableSlotApi[];
  /** Break/lunch column definitions computed from the first parsed sheet block */
  breaks: TimetableBreakApi[];
  meta: {
    departments: string[];
    years: number[];
    sections: string[];
    generatedAt: string;
  };
}

const DAY_MAP: Record<string, number> = {
  MON: 1,
  'MON.': 1,
  MONDAY: 1,
  TUE: 2,
  'TUE.': 2,
  TUESDAY: 2,
  WED: 3,
  'WED.': 3,
  WEDNESDAY: 3,
  THU: 4,
  'THU.': 4,
  THURSDAY: 4,
  FRI: 5,
  'FRI.': 5,
  FRIDAY: 5,
  SAT: 6,
  'SAT.': 6,
  SATURDAY: 6,
};

const ROMAN_YEAR_MAP: Record<string, number> = {
  I: 1,
  II: 2,
  III: 3,
  IV: 4,
};

const text = (value: unknown): string => {
  if (value === null || value === undefined) {
    return '';
  }
  return String(value).replace(/\s+/g, ' ').trim();
};

const parseTimeRange = (value: string): { start: string; end: string } | null => {
  const match = value.match(/(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})/);
  if (!match) {
    return null;
  }

  const toFullTime = (segment: string) => `${segment.padStart(5, '0')}:00`;

  return {
    start: toFullTime(match[1]),
    end: toFullTime(match[2]),
  };
};

const parseSheetIdentity = (value: string): { department: string; year: number; section: string } | null => {
  const normalized = text(value).toUpperCase();
  const match = normalized.match(/^(I{1,3}|IV|\d+)\s+([A-Z][A-Z ]+)-([A-Z])$/);
  if (!match) {
    return null;
  }

  const yearToken = match[1];
  const year = ROMAN_YEAR_MAP[yearToken] ?? Number.parseInt(yearToken, 10);
  if (!Number.isFinite(year)) {
    return null;
  }

  return {
    department: match[2].replace(/\s+/g, ' ').trim(),
    year,
    section: match[3],
  };
};

// Check raw cell value (preserving newlines) for break/lunch/empty
const shouldSkipCell = (rawValue: string): boolean => {
  const firstLine = (rawValue.split('\n')[0] ?? '').replace(/\s+/g, ' ').trim().toUpperCase();
  return !firstLine || firstLine === 'BREAK' || firstLine === 'LUNCH' || firstLine === 'B' || firstLine === 'L';
};

/** Returns 'break' | 'lunch' if the period-row entry looks like a break/lunch time-only slot */
const classifyBreakColumn = (periodEntry: string, timeEntry: string): 'break' | 'lunch' | null => {
  const p = periodEntry.trim();
  // A break column has a time range in the PERIOD row (not a number) or the time row has a range
  // while the period row itself has a time range instead of a period number.
  if (parseTimeRange(p)) {
    // The period row contains a time range (e.g. '09:55 - 10:10') — this is a break gap column
    const lowerP = p.toLowerCase();
    if (lowerP.includes('12') || lowerP.includes('1:') || lowerP.includes('lunch')) {
      return 'lunch';
    }
    return 'break';
  }
  // Also check if the time row has an entry suggesting break/lunch
  const t = timeEntry.trim();
  if (t && !parseTimeRange(t)) {
    // Non-time text in time row (could be 'BREAK' text)
    const upper = t.toUpperCase();
    if (upper.includes('LUNCH')) return 'lunch';
    if (upper.includes('BREAK')) return 'break';
  }
  return null;
};

const parseRoomId = (lines: string[]): string => {
  const roomMatch = lines.join(' ').match(/\b(?:[A-Z]{1,4}-)?\d{3}[A-Z]?\b/);
  return roomMatch?.[0] ?? 'TBD';
};

// Parse a raw cell value that may contain \n-separated lines:
//   Line 0: subject abbreviation (e.g. "BDA", "MAD-LAB", "OE")
//   Line 1: room number  (e.g. "614B", "612") OR NPTEL tag like "(NPTEL-605)"
//   Line 2+: faculty name (optional)
const parseSubjectCell = (rawValue: string): {
  subjectCode: string;
  subjectName: string;
  roomId: string;
  facultyName?: string;
  isLab: boolean;
} => {
  const lines = rawValue
    .split('\n')
    .map((entry) => entry.replace(/\s+/g, ' ').trim())
    .filter(Boolean);

  const subjectCode = lines[0] || 'UNKNOWN';

  // Room: second line that is purely a room number (3 digits + optional letter)
  const isRoomToken = (s: string) => /^\d{3}[A-Z]?$/.test(s);
  const roomLine = lines[1] && isRoomToken(lines[1]) ? lines[1] : undefined;
  const roomId = roomLine ?? parseRoomId(lines);

  // Faculty: first line (after line 0) that starts with a title prefix,
  // OR the third line if it's not a room-number and not an NPTEL tag
  const facultyName =
    lines.slice(1).find((line) => /^(DR\.?|MR\.?|MS\.?|MRS\.?)\b/i.test(line)) ??
    (lines[2] && !isRoomToken(lines[2]) && !/^\(NPTEL/i.test(lines[2]) ? lines[2] : undefined);

  // Strip any leading punctuation (e.g. ":" before faculty name in some cells)
  const cleanFaculty = facultyName?.replace(/^[^A-Za-z]+/, '').trim() || undefined;

  const isLab = /-LAB\b|\(P\)/i.test(subjectCode);

  return { subjectCode, subjectName: subjectCode, roomId, facultyName: cleanFaculty, isLab };
};

export async function loadBundledTimetableDataset(): Promise<BundledTimetableDataset> {
  const response = await fetch(timetableWorkbookUrl);
  if (!response.ok) {
    throw new Error('Failed to load bundled timetable workbook');
  }

  const arrayBuffer = await response.arrayBuffer();
  const workbook = XLSX.read(arrayBuffer, { type: 'array' });
  const slots: TimetableSlotApi[] = [];
  // Collect break/lunch definitions from the first successfully parsed sheet block
  let globalBreaks: TimetableBreakApi[] = [];

  for (const sheetName of workbook.SheetNames) {
    const worksheet = workbook.Sheets[sheetName];
    const rows = XLSX.utils.sheet_to_json(worksheet, { header: 1, defval: '' }) as unknown[][];

    // Build a map from "row,col" (0-indexed) → column span, using the worksheet's merge ranges.
    // When a cell is merged across N columns in Excel, only the top-left cell holds the value;
    // adjacent merged cells are empty. The merge map lets us look up the real span.
    const mergeColSpan = new Map<string, number>();
    for (const merge of (worksheet['!merges'] ?? [])) {
      const colSpan = merge.e.c - merge.s.c + 1;
      if (colSpan > 1) {
        // Key by the top-left cell of the merge (0-indexed row and col)
        mergeColSpan.set(`${merge.s.r},${merge.s.c}`, colSpan);
      }
    }

    // Scan ALL rows to find every section identity block within this sheet.
    // Some sheets (e.g. "III AIML") contain A-E sections stacked vertically.
    const sectionBlocks: Array<{
      rowIndex: number;
      identity: NonNullable<ReturnType<typeof parseSheetIdentity>>;
    }> = [];
    for (let scanIndex = 0; scanIndex < rows.length; scanIndex += 1) {
      const parsed = parseSheetIdentity(text(rows[scanIndex]?.[0]));
      if (parsed) {
        sectionBlocks.push({ rowIndex: scanIndex, identity: parsed });
      }
    }

    for (let blockIdx = 0; blockIdx < sectionBlocks.length; blockIdx += 1) {
      const { rowIndex: identityRowIndex, identity } = sectionBlocks[blockIdx];
      // Day rows for this section stop at the next section identity (or end of sheet)
      const nextBlockStart = sectionBlocks[blockIdx + 1]?.rowIndex ?? rows.length;

      const periodRow = rows[identityRowIndex + 1] ?? [];
      const timeRow = rows[identityRowIndex + 2] ?? [];

      // Build period columns and also identify break/lunch columns.
      // A break/lunch column is one where the period row has a time-range string (not a number)
      // and there is NO valid period number.
      const columns: Array<{
        columnIndex: number;
        period: number;
        startTime: string;
        endTime: string;
      }> = [];

      const breakColumns: Array<{
        columnIndex: number;
        kind: 'break' | 'lunch';
        startTime: string;
        endTime: string;
        /** Insert after this period (the column immediately before this break column) */
        afterPeriod: number;
      }> = [];

      let lastSeenPeriod = 0;
      for (let columnIndex = 1; columnIndex < Math.max(periodRow.length, timeRow.length); columnIndex += 1) {
        const periodEntry = text(periodRow[columnIndex]);
        const timeEntry = text(timeRow[columnIndex]);

        // Does the time row hold a valid time range for this column?
        const timeRange = parseTimeRange(timeEntry) ?? parseTimeRange(periodEntry);
        const period = Number(periodEntry);

        if (timeRange && Number.isFinite(period) && period > 0) {
          // Normal period column
          columns.push({ columnIndex, period, startTime: timeRange.start, endTime: timeRange.end });
          lastSeenPeriod = period;
        } else if (timeRange && !Number.isFinite(period)) {
          // Break/lunch column — period row has a time string but no numeric period
          const breakTimeRange = parseTimeRange(periodEntry) ?? timeRange;
          const kind = classifyBreakColumn(periodEntry, timeEntry);
          if (kind) {
            breakColumns.push({
              columnIndex,
              kind,
              startTime: breakTimeRange.start,
              endTime: breakTimeRange.end,
              afterPeriod: lastSeenPeriod,
            });
          }
        }
      }

      // Populate global breaks once from the first block that has both periods and breaks
      if (globalBreaks.length === 0 && breakColumns.length > 0 && columns.length > 0) {
        globalBreaks = breakColumns.map((bc, index) => ({
          kind: bc.kind,
          sortOrder: bc.afterPeriod * 10 + 1 + index,
          start_time: `${bc.startTime}:00`,
          end_time: `${bc.endTime}:00`,
        }));
      }

      for (let rowIndex = identityRowIndex + 3; rowIndex < nextBlockStart; rowIndex += 1) {
        const dayLabel = text(rows[rowIndex]?.[0]).toUpperCase().replace(/\.$/, '');
        const dayOfWeek = DAY_MAP[dayLabel];
        if (!dayOfWeek) {
          continue;
        }

        for (let colIdx = 0; colIdx < columns.length; colIdx += 1) {
          const column = columns[colIdx];
          // Use raw String() to preserve internal \n separating subject/room/faculty
          const rawCell = String(rows[rowIndex]?.[column.columnIndex] ?? '').trim();
          if (shouldSkipCell(rawCell)) {
            continue;
          }

          const parsedCell = parseSubjectCell(rawCell);

          // Determine column span from the Excel merge map.
          // The merge map key is "0-indexed-row,0-indexed-col".
          // sheet_to_json uses 0-indexed rows for !merges, matching our rowIndex directly.
          const excelColSpan = mergeColSpan.get(`${rowIndex},${column.columnIndex}`) ?? 1;
          // Convert column span in the raw sheet into a period span:
          // count how many period columns fall within this merge range.
          let span = 1;
          if (excelColSpan > 1) {
            const mergeEndCol = column.columnIndex + excelColSpan - 1;
            span = columns.filter(
              (c) => c.columnIndex >= column.columnIndex && c.columnIndex <= mergeEndCol
            ).length;
          }

          slots.push({
            id: `${sheetName.trim()}-${identity.section}-${dayOfWeek}-${column.period}`,
            department: identity.department,
            year: identity.year,
            section: identity.section,
            day_of_week: dayOfWeek,
            period: column.period,
            start_time: column.startTime,
            end_time: column.endTime,
            subject_code: parsedCell.subjectCode,
            subject_name: parsedCell.subjectName,
            room_id: parsedCell.roomId,
            faculty_name: parsedCell.facultyName,
            is_lab: parsedCell.isLab,
            span: span > 1 ? span : undefined,
            effective_from: undefined,
          });
        }
      }
    }
  }

  return {
    slots,
    breaks: globalBreaks,
    meta: {
      departments: Array.from(new Set(slots.map((slot) => slot.department))).sort(),
      years: Array.from(new Set(slots.map((slot) => slot.year))).sort((left, right) => left - right),
      sections: Array.from(new Set(slots.map((slot) => slot.section))).sort(),
      generatedAt: new Date().toISOString(),
    },
  };
}