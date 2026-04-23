import enrollment2023Raw from '../enrollment_2023.csv?raw';
import enrollment2024Raw from '../enrollment_2024.csv?raw';
import enrollment2025Raw from '../enrollment_2025.csv?raw';

export interface EnrollmentStudent extends Record<string, unknown> {
  student_id: string;
  name: string;
  roll_number: string;
  branch: string;
  year: string;
  section: string;
  dob: string;
  photo_path: string;
}

export type StudentHierarchy = Record<
  string,
  Record<string, Record<string, EnrollmentStudent[]>>
>;

const RAW_BY_YEAR: Record<string, string> = {
  '2023': enrollment2023Raw,
  '2024': enrollment2024Raw,
  '2025': enrollment2025Raw,
};

const REQUIRED_HEADERS = [
  'student_id',
  'name',
  'roll_number',
  'branch',
  'year',
  'section',
  'dob',
  'photo_path',
];

function normalizeCell(value: string): string {
  return value.trim();
}

function parseCsvRows(csvText: string): string[][] {
  const rows: string[][] = [];
  let currentRow: string[] = [];
  let currentCell = '';
  let inQuotes = false;

  for (let i = 0; i < csvText.length; i += 1) {
    const ch = csvText[i];
    const next = i + 1 < csvText.length ? csvText[i + 1] : '';

    if (ch === '"') {
      if (inQuotes && next === '"') {
        currentCell += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
      continue;
    }

    if (!inQuotes && ch === ',') {
      currentRow.push(normalizeCell(currentCell));
      currentCell = '';
      continue;
    }

    if (!inQuotes && (ch === '\n' || ch === '\r')) {
      if (ch === '\r' && next === '\n') {
        i += 1;
      }
      currentRow.push(normalizeCell(currentCell));
      currentCell = '';
      if (currentRow.some((cell) => cell.length > 0)) {
        rows.push(currentRow);
      }
      currentRow = [];
      continue;
    }

    currentCell += ch;
  }

  if (currentCell.length > 0 || currentRow.length > 0) {
    currentRow.push(normalizeCell(currentCell));
    if (currentRow.some((cell) => cell.length > 0)) {
      rows.push(currentRow);
    }
  }

  return rows;
}

function assertHeaders(headers: string[]): void {
  const missing = REQUIRED_HEADERS.filter((header) => !headers.includes(header));
  if (missing.length > 0) {
    throw new Error(`Enrollment CSV missing required headers: ${missing.join(', ')}`);
  }
}

function parseEnrollmentCsv(csvText: string): EnrollmentStudent[] {
  const rows = parseCsvRows(csvText);
  if (rows.length === 0) {
    return [];
  }

  const headers = rows[0];
  assertHeaders(headers);

  return rows.slice(1).map((row) => {
    const record: Record<string, string> = {};
    headers.forEach((header, idx) => {
      record[header] = row[idx] ?? '';
    });

    return {
      student_id: record.student_id,
      name: record.name,
      roll_number: record.roll_number,
      branch: record.branch,
      year: record.year,
      section: String(record.section ?? '').trim(),
      dob: record.dob,
      photo_path: record.photo_path,
    };
  });
}

export function loadEnrollmentByYear(): Record<string, EnrollmentStudent[]> {
  return Object.fromEntries(
    Object.entries(RAW_BY_YEAR).map(([year, raw]) => [year, parseEnrollmentCsv(raw)]),
  );
}

export function buildHierarchy(students: EnrollmentStudent[]): StudentHierarchy {
  return students.reduce<StudentHierarchy>((acc, student) => {
    const year = student.year;
    const branch = student.branch.toUpperCase();
    const section = String(student.section);

    if (!acc[year]) {
      acc[year] = {};
    }
    if (!acc[year][branch]) {
      acc[year][branch] = {};
    }
    if (!acc[year][branch][section]) {
      acc[year][branch][section] = [];
    }

    acc[year][branch][section].push(student);
    return acc;
  }, {});
}

export function loadHierarchy(): {
  hierarchy: StudentHierarchy;
  flatByYear: Record<string, EnrollmentStudent[]>;
  rawByYear: Record<string, string>;
} {
  const byYear = loadEnrollmentByYear();
  const allStudents = Object.values(byYear).flat();
  return {
    hierarchy: buildHierarchy(allStudents),
    flatByYear: byYear,
    rawByYear: RAW_BY_YEAR,
  };
}
