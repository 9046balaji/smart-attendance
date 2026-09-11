import { setupWorker } from 'msw/browser';
import { handlers } from './handlers';
import { demoMeta } from './db/foundation';
import { cohortStats } from './db/people';
import { attendanceStats } from './db/attendance';
import { operationsStats } from './db/operations';

export const worker = setupWorker(...handlers);

export async function startMockWorker(): Promise<void> {
  await worker.start({
    // Unhandled requests fall through to the real network. That matters: it
    // keeps Vite HMR, source maps and font loading working, and it means a
    // missing handler shows up as a real 404 rather than being silently
    // swallowed.
    onUnhandledRequest: 'bypass',
    quiet: true,
    serviceWorker: { url: '/mockServiceWorker.js' },
  });

  console.info(
    `%c SmartClass demo mode %c seeded fixtures active`,
    'background:#4F46D6;color:#fff;padding:2px 6px;border-radius:3px 0 0 3px',
    'background:#171F30;color:#E9EDF5;padding:2px 6px;border-radius:0 3px 3px 0'
  );
  console.table({
    'frozen today': demoMeta.generated_for,
    students: cohortStats.total,
    'at risk (<75%)': cohortStats.at_risk,
    'detained (<65%)': cohortStats.detained,
    sections: demoMeta.sections,
    courses: demoMeta.courses,
    'timetable slots': attendanceStats.timetable_slots,
    sessions: attendanceStats.sessions_total,
    'recognition events': attendanceStats.recognition_events,
    'devices online': `${operationsStats.devices_online}/${operationsStats.devices_total}`,
    grievances: operationsStats.grievances,
    'audit entries': operationsStats.audit_entries,
  });
}
