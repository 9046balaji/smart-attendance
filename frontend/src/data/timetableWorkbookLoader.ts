import * as XLSX from 'xlsx';

import type { TimetableBreakApi, TimetableSlotApi } from '@/hooks/useTimetable';

import timetableWorkbookUrl from '../../timetable_acse.xlsx?url';

interface BundledTimetableDataset {
  slots: TimetableSlotApi[];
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

const shouldSkipCell = (rawValue: string): boolean => {
  const firstLine = (rawValue.split('\n')[0] ?? '').replace(/\s+/g, ' ').trim().toUpperCase();
  return !firstLine || firstLine === 'BREAK' || firstLine === 'LUNCH' || firstLine === 'B' || firstLine === 'L';
};

const classifyBreakColumn = (periodEntry: string, timeEntry: string): 'break' | 'lunch' | null => {
  const p = periodEntry.trim();
  if (parseTimeRange(p)) {
    const lowerP = p.toLowerCase();
    if (lowerP.includes('12') || lowerP.includes('1:') || lowerP.includes('lunch')) {
      return 'lunch';
    }
    return 'break';
  }
  const t = timeEntry.trim();
  if (t && !parseTimeRange(t)) {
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
  const isRoomToken = (s: string) => /^\d{3}[A-Z]?$/.test(s);
  const roomLine = lines[1] && isRoomToken(lines[1]) ? lines[1] : undefined;
  const roomId = roomLine ?? parseRoomId(lines);

  const facultyName =
    lines.slice(1).find((line) => /^(DR\.?|MR\.?|MS\.?|MRS\.?)\b/i.test(line)) ??
    (lines[2] && !isRoomToken(lines[2]) && !/^\(NPTEL/i.test(lines[2]) ? lines[2] : undefined);

  const cleanFaculty = facultyName?.replace(/^[^A-Za-z]+/, '').trim() || undefined;
  const isLab = /-LAB\b|\(P\)/i.test(subjectCode);

  return { subjectCode, subjectName: subjectCode, roomId, facultyName: cleanFaculty, isLab };
};

export async function loadBundledTimetableDataset(): Promise<BundledTimetableDataset> {
  const slots: TimetableSlotApi[] = [];
  let globalBreaks: TimetableBreakApi[] = [];

  try {
    const response = await fetch(timetableWorkbookUrl);
    if (!response.ok) {
      throw new Error('Failed to load bundled timetable workbook');
    }

    const arrayBuffer = await response.arrayBuffer();
    const workbook = XLSX.read(arrayBuffer, { type: 'array' });

    for (const sheetName of workbook.SheetNames) {
      const worksheet = workbook.Sheets[sheetName];
      const rows = XLSX.utils.sheet_to_json(worksheet, { header: 1, defval: '' }) as unknown[][];

      const mergeColSpan = new Map<string, number>();
      for (const merge of (worksheet['!merges'] ?? [])) {
        const colSpan = merge.e.c - merge.s.c + 1;
        if (colSpan > 1) {
          mergeColSpan.set(`${merge.s.r},${merge.s.c}`, colSpan);
        }
      }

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
        const nextBlockStart = sectionBlocks[blockIdx + 1]?.rowIndex ?? rows.length;

        const periodRow = rows[identityRowIndex + 1] ?? [];
        const timeRow = rows[identityRowIndex + 2] ?? [];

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
          afterPeriod: number;
        }> = [];

        let lastSeenPeriod = 0;
        for (let columnIndex = 1; columnIndex < Math.max(periodRow.length, timeRow.length); columnIndex += 1) {
          const periodEntry = text(periodRow[columnIndex]);
          const timeEntry = text(timeRow[columnIndex]);

          const timeRange = parseTimeRange(timeEntry) ?? parseTimeRange(periodEntry);
          const period = Number(periodEntry);

          if (timeRange && Number.isFinite(period) && period > 0) {
            columns.push({ columnIndex, period, startTime: timeRange.start, endTime: timeRange.end });
            lastSeenPeriod = period;
          } else if (timeRange && !Number.isFinite(period)) {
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
            const rawCell = String(rows[rowIndex]?.[column.columnIndex] ?? '').trim();
            if (shouldSkipCell(rawCell)) {
              continue;
            }

            const parsedCell = parseSubjectCell(rawCell);

            const excelColSpan = mergeColSpan.get(`${rowIndex},${column.columnIndex}`) ?? 1;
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
  } catch (err) {
    console.warn('[timetableWorkbookLoader] Could not load timetable workbook:', err);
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