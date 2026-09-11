import { Rand, times } from '../rng';
import { DEMO_TODAY, daysAhead, isoDate } from '../clock';

/* ── Types ─────────────────────────────────────────────────────────────── */

export interface Campus {
  id: string;
  name: string;
  code: string;
  lat: number;
  lng: number;
  buildings: number;
  is_primary: boolean;
}

export interface Department {
  id: string;
  code: string;
  name: string;
  school: string;
  hod_name: string;
  student_count: number;
  faculty_count: number;
}

export interface Regulation {
  id: string;
  code: string;
  name: string;
  effective_from: string;
  min_attendance_pct: number;
  condonation_floor_pct: number;
  total_credits: number;
  is_active: boolean;
}

export interface Course {
  id: string;
  code: string;
  title: string;
  department_code: string;
  regulation_code: string;
  year: number;
  semester: number;
  credits: number;
  lecture_hours: number;
  tutorial_hours: number;
  practical_hours: number;
  type: 'core' | 'elective' | 'lab' | 'project';
}

export interface Section {
  id: string;
  name: string;
  department_code: string;
  year: number;
  semester: number;
  strength: number;
  room: string;
  advisor_name: string;
  /** Detailed per-record attendance exists only for showcase sections. */
  is_showcase: boolean;
}

export interface Holiday {
  date: string;
  name: string;
  type: 'national' | 'regional' | 'institutional';
}

export interface AcademicTerm {
  id: string;
  academic_year: string;
  semester: number;
  starts_on: string;
  ends_on: string;
  working_days: number;
  is_current: boolean;
}

/* ── Source vocabulary ─────────────────────────────────────────────────── */

const DEPARTMENTS: Array<[code: string, name: string, school: string]> = [
  ['CSE', 'Computer Science & Engineering', 'School of Engineering'],
  ['AIML', 'Artificial Intelligence & Machine Learning', 'School of Engineering'],
  ['ECE', 'Electronics & Communication Engineering', 'School of Engineering'],
  ['EEE', 'Electrical & Electronics Engineering', 'School of Engineering'],
  ['MECH', 'Mechanical Engineering', 'School of Engineering'],
  ['CIVIL', 'Civil Engineering', 'School of Engineering'],
  ['IT', 'Information Technology', 'School of Computing'],
  ['DS', 'Data Science', 'School of Computing'],
  ['CSBS', 'Computer Science & Business Systems', 'School of Computing'],
  ['BT', 'Biotechnology', 'School of Sciences'],
  ['MBA', 'Business Administration', 'School of Management'],
  ['MCA', 'Computer Applications', 'School of Computing'],
];

/** The six branches that carry full section/roster detail in the demo. */
export const CORE_BRANCHES = ['CSE', 'AIML', 'ECE', 'EEE', 'MECH', 'IT'] as const;

const COURSE_TITLES: Record<string, string[]> = {
  CSE: ['Data Structures', 'Operating Systems', 'Computer Networks', 'Database Systems', 'Compiler Design', 'Software Engineering', 'Theory of Computation', 'Distributed Systems'],
  AIML: ['Machine Learning', 'Deep Learning', 'Computer Vision', 'Natural Language Processing', 'Reinforcement Learning', 'Neural Networks', 'Pattern Recognition', 'Generative Models'],
  ECE: ['Signals & Systems', 'Digital Electronics', 'VLSI Design', 'Embedded Systems', 'Communication Theory', 'Antenna Design', 'Microprocessors', 'Control Systems'],
  EEE: ['Electrical Machines', 'Power Systems', 'Power Electronics', 'Circuit Theory', 'Renewable Energy', 'Switchgear & Protection', 'Electrical Drives', 'High Voltage Engineering'],
  MECH: ['Thermodynamics', 'Fluid Mechanics', 'Machine Design', 'Heat Transfer', 'Manufacturing Processes', 'Robotics', 'Finite Element Analysis', 'Automobile Engineering'],
  CIVIL: ['Structural Analysis', 'Geotechnical Engineering', 'Transportation Engineering', 'Environmental Engineering', 'Concrete Technology', 'Surveying', 'Hydrology', 'Construction Management'],
  IT: ['Web Technologies', 'Cloud Computing', 'Information Security', 'Mobile Computing', 'DevOps Practices', 'Service Oriented Architecture', 'Data Mining', 'Blockchain Systems'],
  DS: ['Statistical Inference', 'Data Visualisation', 'Big Data Analytics', 'Time Series Analysis', 'Predictive Modelling', 'Data Engineering', 'Bayesian Methods', 'Experiment Design'],
  CSBS: ['Business Analytics', 'Enterprise Systems', 'Financial Modelling', 'Operations Research', 'Digital Marketing Systems', 'Supply Chain Analytics', 'Corporate Finance', 'Strategy & Innovation'],
  BT: ['Molecular Biology', 'Genetic Engineering', 'Bioprocess Engineering', 'Immunology', 'Bioinformatics', 'Enzyme Technology', 'Cell Culture', 'Downstream Processing'],
  MBA: ['Marketing Management', 'Organisational Behaviour', 'Financial Accounting', 'Business Statistics', 'Human Resource Management', 'Strategic Management', 'Operations Management', 'Entrepreneurship'],
  MCA: ['Advanced Java', 'Python Programming', 'Software Architecture', 'Mobile App Development', 'Data Warehousing', 'Computer Graphics', 'Cyber Forensics', 'Cloud Native Design'],
};

const FIRST_NAMES = [
  'Aarav', 'Ananya', 'Vihaan', 'Diya', 'Arjun', 'Ishita', 'Reyansh', 'Saanvi', 'Krishna', 'Aditi',
  'Rohan', 'Meera', 'Kabir', 'Nithya', 'Aryan', 'Kavya', 'Vivaan', 'Riya', 'Dhruv', 'Sneha',
  'Karthik', 'Lakshmi', 'Siddharth', 'Pooja', 'Rahul', 'Divya', 'Nikhil', 'Harini', 'Varun', 'Anjali',
  'Manoj', 'Swathi', 'Praveen', 'Bhavana', 'Sandeep', 'Keerthi', 'Rakesh', 'Sindhu', 'Naveen', 'Tejaswi',
];

const LAST_NAMES = [
  'Reddy', 'Sharma', 'Rao', 'Naidu', 'Patel', 'Kumar', 'Verma', 'Chowdary', 'Prasad', 'Nair',
  'Iyer', 'Menon', 'Gupta', 'Joshi', 'Desai', 'Pillai', 'Bhat', 'Sastry', 'Varma', 'Mehta',
];

export function personName(rand: Rand): string {
  return `${rand.pick(FIRST_NAMES)} ${rand.pick(LAST_NAMES)}`;
}

/* ── Builders ──────────────────────────────────────────────────────────── */

const rand = new Rand('foundation:v1');

export const campuses: Campus[] = [
  { id: 'CMP-01', name: 'Vadlamudi Main Campus', code: 'MAIN', lat: 16.2333, lng: 80.5525, buildings: 22, is_primary: true },
  { id: 'CMP-02', name: 'South Campus', code: 'SOUTH', lat: 16.2185, lng: 80.5641, buildings: 9, is_primary: false },
  { id: 'CMP-03', name: 'Guntur City Centre', code: 'CITY', lat: 16.3067, lng: 80.4365, buildings: 4, is_primary: false },
];

export const departments: Department[] = DEPARTMENTS.map(([code, name, school]) => ({
  id: `DEPT-${code}`,
  code,
  name,
  school,
  hod_name: personName(rand),
  student_count: rand.int(120, 340),
  faculty_count: rand.int(9, 22),
}));

export const regulations: Regulation[] = [
  { id: 'REG-R19', code: 'R19', name: 'Regulation 2019', effective_from: '2019-07-01', min_attendance_pct: 75, condonation_floor_pct: 65, total_credits: 160, is_active: false },
  { id: 'REG-R20', code: 'R20', name: 'Regulation 2020', effective_from: '2020-07-01', min_attendance_pct: 75, condonation_floor_pct: 65, total_credits: 160, is_active: false },
  { id: 'REG-R21', code: 'R21', name: 'Regulation 2021', effective_from: '2021-07-01', min_attendance_pct: 75, condonation_floor_pct: 65, total_credits: 158, is_active: false },
  { id: 'REG-R22', code: 'R22', name: 'Regulation 2022', effective_from: '2022-07-01', min_attendance_pct: 75, condonation_floor_pct: 65, total_credits: 156, is_active: true },
  { id: 'REG-R22A', code: 'R22A', name: 'Regulation 2022 (Amended)', effective_from: '2024-07-01', min_attendance_pct: 75, condonation_floor_pct: 60, total_credits: 156, is_active: true },
  { id: 'REG-R25', code: 'R25', name: 'Regulation 2025 (Draft)', effective_from: '2025-07-01', min_attendance_pct: 80, condonation_floor_pct: 65, total_credits: 152, is_active: false },
];

export const courses: Course[] = DEPARTMENTS.flatMap(([code]) => {
  const titles = COURSE_TITLES[code] ?? [];
  const courseRand = new Rand(`courses:${code}`);
  return titles.map((title, index) => {
    const year = Math.floor(index / 2) + 1;
    const type: Course['type'] =
      index % 4 === 3 ? 'lab' : index % 4 === 2 ? 'elective' : 'core';
    const lecture = type === 'lab' ? 0 : courseRand.int(2, 3);
    const practical = type === 'lab' ? 3 : courseRand.bool(0.35) ? 2 : 0;
    return {
      id: `${code}-${300 + index}`,
      code: `${code}${300 + index}`,
      title,
      department_code: code,
      regulation_code: 'R22',
      year: Math.min(year, 4),
      semester: (index % 2) + 1,
      credits: lecture + practical / 2 + 1,
      lecture_hours: lecture,
      tutorial_hours: type === 'core' ? 1 : 0,
      practical_hours: practical,
      type,
    };
  });
});

/**
 * 48 sections: 4 years x 6 core branches x 2 sections. The first six are
 * flagged `is_showcase` — those carry full per-student attendance records,
 * everything else is served from daily rollups. See the note in the Surface
 * Plan about why full fidelity for all 48 is neither affordable nor useful.
 */
export const sections: Section[] = CORE_BRANCHES.flatMap((code, branchIndex) =>
  times(4, (yearIndex) =>
    ['A', 'B'].map((suffix, sectionIndex) => {
      const sectionRand = new Rand(`section:${code}:${yearIndex}:${suffix}`);
      const year = yearIndex + 1;
      const flatIndex = branchIndex * 8 + yearIndex * 2 + sectionIndex;
      return {
        id: `SEC-${code}-${year}${suffix}`,
        name: `${year} ${code} ${suffix}`,
        department_code: code,
        year,
        semester: year * 2 - 1,
        strength: sectionRand.int(45, 62),
        room: `${sectionRand.pick(['A', 'B', 'C', 'D'])}-${sectionRand.int(101, 415)}`,
        advisor_name: personName(sectionRand),
        is_showcase: flatIndex < 6,
      };
    })
  ).flat()
);

export const showcaseSections = sections.filter((s) => s.is_showcase);

export const holidays: Holiday[] = [
  { date: '2026-01-26', name: 'Republic Day', type: 'national' },
  { date: '2026-03-04', name: 'Holi', type: 'national' },
  { date: '2026-03-21', name: 'Ugadi', type: 'regional' },
  { date: '2026-04-14', name: 'Ambedkar Jayanti', type: 'national' },
  { date: '2026-05-01', name: 'Labour Day', type: 'national' },
  { date: '2026-06-26', name: 'Bakrid', type: 'national' },
  { date: '2026-08-15', name: 'Independence Day', type: 'national' },
  { date: '2026-08-26', name: 'Vinayaka Chaviti', type: 'regional' },
  { date: '2026-09-14', name: 'Institution Foundation Day', type: 'institutional' },
  { date: '2026-10-02', name: 'Gandhi Jayanti', type: 'national' },
  { date: '2026-10-20', name: 'Dussehra', type: 'regional' },
  { date: '2026-11-08', name: 'Diwali', type: 'national' },
  { date: '2026-12-25', name: 'Christmas', type: 'national' },
];

export const terms: AcademicTerm[] = [
  { id: 'TERM-2025-1', academic_year: '2025-26', semester: 1, starts_on: '2025-07-14', ends_on: '2025-11-28', working_days: 92, is_current: false },
  { id: 'TERM-2025-2', academic_year: '2025-26', semester: 2, starts_on: '2025-12-15', ends_on: '2026-04-24', working_days: 90, is_current: false },
  { id: 'TERM-2026-1', academic_year: '2026-27', semester: 1, starts_on: '2026-07-13', ends_on: '2026-11-27', working_days: 92, is_current: true },
];

export const currentTerm = terms.find((t) => t.is_current) ?? terms[terms.length - 1];

export const examWindows = times(6, (index) => ({
  id: `EXAM-W${index + 1}`,
  name: ['Mid-term I', 'Mid-term II', 'Lab Internal', 'Model Exam', 'End Semester', 'Supplementary'][index],
  starts_on: isoDate(daysAhead(index * 14 - 20)),
  ends_on: isoDate(daysAhead(index * 14 - 15)),
  term_id: currentTerm.id,
}));

export const demoMeta = {
  generated_for: isoDate(DEMO_TODAY),
  seed: 'smartclass-demo-v1',
  campuses: campuses.length,
  departments: departments.length,
  sections: sections.length,
  courses: courses.length,
};
