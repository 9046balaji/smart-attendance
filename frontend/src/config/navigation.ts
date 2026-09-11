import {
  LayoutDashboard, Clock, MonitorPlay, CheckSquare, Users, Calendar, FileText,
  Camera, Settings, ShieldAlert, ClipboardCheck, FileQuestion, Bell, BarChart3,
  GraduationCap, BookOpen, Bot, ScanFace, Building2, Briefcase, BedDouble,
  Library, Archive, Award, MessageSquareWarning, CalendarCog,
} from 'lucide-react';

/**
 * T7.4 — one navigation source of truth, grouped into six domains.
 *
 * A flat 30-item sidebar is not navigable; superadmin sees 32 routes and admin
 * 30, presented as two undifferentiated lists. Grouping by domain plus the
 * command palette is the fix, and both now read from this file — previously the
 * list lived only inside Sidebar.tsx, so nothing else could reuse it.
 *
 * `keywords` exists for the palette's fuzzy match: users search for what a page
 * does ("defaulter", "shortage") more often than its label.
 */

export interface NavEntry {
  /** Must match the page id in ROLE_PAGES — access is checked against it. */
  id: string;
  label: string;
  path: string;
  icon: React.ElementType;
  keywords?: string;
}

export interface NavGroup {
  id: string;
  label: string;
  items: NavEntry[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    id: 'daily',
    label: 'Daily',
    items: [
      { id: 'overview', label: 'Overview', path: '/overview', icon: LayoutDashboard, keywords: 'home dashboard start today' },
      { id: 'sessions', label: 'Live Sessions', path: '/sessions', icon: MonitorPlay, keywords: 'class ongoing running period now' },
      { id: 'section-attendance', label: 'Scan Attendance', path: '/section-attendance', icon: ScanFace, keywords: 'camera capture face recognise mark' },
      { id: 'attendance', label: 'Attendance Log', path: '/attendance', icon: Clock, keywords: 'records events history present absent' },
      { id: 'override', label: 'Manual Override', path: '/override', icon: CheckSquare, keywords: 'correct fix amend edit mark' },
      { id: 'timetable', label: 'Class Timetable', path: '/timetable', icon: Calendar, keywords: 'schedule periods slots weekly' },
    ],
  },
  {
    id: 'people',
    label: 'People',
    items: [
      { id: 'students', label: 'Students Directory', path: '/students', icon: Users, keywords: 'roster roll number enrolment search' },
      { id: 'student-hierarchy', label: 'Student Hierarchy', path: '/student-hierarchy', icon: GraduationCap, keywords: 'branch year section tree' },
      { id: 'users', label: 'User Management', path: '/users', icon: Users, keywords: 'accounts roles staff permissions access' },
      { id: 'faculty-workload', label: 'Faculty Workload', path: '/faculty-workload', icon: BarChart3, keywords: 'teaching hours load balance staff' },
      { id: 'sabbatical', label: 'Sabbatical Registry', path: '/sabbatical', icon: Award, keywords: 'leave research fellowship faculty' },
    ],
  },
  {
    id: 'academics',
    label: 'Academics',
    items: [
      { id: 'compliance', label: 'R22 Compliance', path: '/compliance', icon: ClipboardCheck, keywords: 'defaulter shortage 75 percent threshold condonation risk' },
      { id: 'curriculum', label: 'Curriculum Registry', path: '/curriculum', icon: BookOpen, keywords: 'regulation credits courses syllabus R22' },
      { id: 'exam-console', label: 'Exam Console', path: '/exam-console', icon: CalendarCog, keywords: 'seating hall ticket invigilator rooms' },
      { id: 'mark-appeal', label: 'Mark Appeals', path: '/mark-appeal', icon: FileText, keywords: 'revaluation marks dispute internal' },
      { id: 'mooc', label: 'MOOC & Certifications', path: '/mooc', icon: BookOpen, keywords: 'nptel coursera online course certificate' },
      { id: 'timetable-author', label: 'Timetable Author', path: '/timetable-author', icon: Calendar, keywords: 'build edit publish slots schedule' },
    ],
  },
  {
    id: 'requests',
    label: 'Requests',
    items: [
      { id: 'leave-od', label: 'Leave & OD Requests', path: '/leave-od', icon: FileQuestion, keywords: 'on duty medical approve reject condonation' },
      { id: 'grievances', label: 'Grievance Desk', path: '/grievances', icon: MessageSquareWarning, keywords: 'complaint sla ticket dispute redressal' },
      { id: 'notifications', label: 'Notifications', path: '/notifications', icon: Bell, keywords: 'sms email guardian parent alert send' },
    ],
  },
  {
    id: 'insights',
    label: 'Insights',
    items: [
      { id: 'analytics', label: 'Analytics Console', path: '/analytics', icon: BarChart3, keywords: 'charts trends metrics insight' },
      { id: 'student-analytics', label: 'Student Analytics', path: '/student-analytics', icon: GraduationCap, keywords: 'cohort performance marks attendance' },
      { id: 'summary', label: 'Reports & Summary', path: '/summary', icon: FileText, keywords: 'export naac accreditation download' },
      { id: 'student-reports', label: 'Student Reports', path: '/student-reports', icon: FileText, keywords: 'per student report card export' },
    ],
  },
  {
    id: 'campus',
    label: 'Campus',
    items: [
      { id: 'placement-sync', label: 'Placement Sync', path: '/placement-sync', icon: Briefcase, keywords: 'company drive offer package recruitment' },
      { id: 'hostel-sync', label: 'Hostel Outings', path: '/hostel-sync', icon: BedDouble, keywords: 'warden pass overdue resident block' },
      { id: 'library-gating', label: 'Library Gating', path: '/library-gating', icon: Library, keywords: 'books overdue fine access block' },
      { id: 'campus-config', label: 'Campus Config', path: '/campus-config', icon: Building2, keywords: 'settings buildings campus institution' },
    ],
  },
  {
    id: 'platform',
    label: 'Platform',
    items: [
      { id: 'devices', label: 'Edge Vision Nodes', path: '/devices', icon: Camera, keywords: 'camera edge node offline firmware health fleet' },
      { id: 'agents', label: 'AI Agent Ops', path: '/agents', icon: Bot, keywords: 'llm agent latency cost runs model' },
      { id: 'archival', label: 'Archival Console', path: '/archival', icon: Archive, keywords: 'retention purge dpdp backup storage' },
      { id: 'audit', label: 'System Audit Logs', path: '/audit', icon: ShieldAlert, keywords: 'security log who did what trail' },
    ],
  },
];

/** Student portal is its own shell and never appears in the staff sidebar. */
export const STUDENT_PORTAL_ENTRY: NavEntry = {
  id: 'student/portal',
  label: 'Student Portal',
  path: '/student/portal',
  icon: GraduationCap,
  keywords: 'student view portal my attendance',
};

export const ALL_NAV_ENTRIES: NavEntry[] = NAV_GROUPS.flatMap((group) => group.items);

/** Settings lives outside the groups — it is a destination, not a domain. */
export const SETTINGS_ENTRY: NavEntry = {
  id: 'campus-config',
  label: 'Settings',
  path: '/campus-config',
  icon: Settings,
};
