import type { Seat, SeatState } from '@/components/three/ClassroomScene';

/**
 * Builds a seating grid from a roster, filling row-major.
 *
 * Lives here rather than in ClassroomView.tsx because a module exporting both
 * a component and a plain function breaks React Fast Refresh.
 */
export function seatsFromRoster(
  roster: Array<{
    id: string;
    name: string;
    roll_no: string;
    state: SeatState;
    confidence?: number;
  }>,
  columns = 10
): Seat[] {
  return roster.map((student, index) => ({
    id: student.id,
    row: Math.floor(index / columns),
    column: index % columns,
    state: student.state,
    student_name: student.name,
    roll_no: student.roll_no,
    confidence: student.confidence,
  }));
}
