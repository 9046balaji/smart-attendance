export const ENDPOINTS = {
  AUTH: {
    LOGIN: '/auth/token',
    REFRESH: '/auth/refresh',
    ME: '/auth/me',
    USERS: '/auth/users',
  },
  DASHBOARD: {
    STATS: '/api/v1/dashboard/stats',
  },
  ATTENDANCE: {
    EVENTS: '/api/v1/attendance/events',
    OVERRIDE: '/api/v1/attendance/override',
    SUMMARY: '/api/v1/attendance/summary',
    REPORT: '/api/v1/attendance/report',
    EXPORT: '/api/v1/attendance/report/export',
    ALERTS: '/api/v1/attendance/alerts',
    RATES: '/api/v1/stats/attendance-rates',
  },
  SESSIONS: {
    BASE: '/api/v1/sessions',
    END: (id: string) => `/api/v1/sessions/${id}/end`,
  },
  STUDENTS: {
    BASE: '/api/v1/students',
    IMPORT: '/api/v1/students/import',
    ENROLL: (id: string) => `/api/v1/students/${id}/enroll-face`,
    STATS: '/api/v1/students/stats',
  },
  TIMETABLE: {
    BASE: '/api/v1/timetable',
    IMPORT: '/api/v1/timetable/import',
    SYNC: '/api/v1/timetable/sync-sessions',
    TODAY: '/api/v1/timetable/today',
  },
  DEVICES: '/api/v1/devices',
  AUDIT: '/api/v1/audit',
}