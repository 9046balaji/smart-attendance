import type { TimetableSlotApi } from '@/hooks/useTimetable';

// Sample ACSE Timetable Data for W.e.f 05-03-2026
// This is a sample structure - adjust based on actual Excel content

export const sampleACSETimetable: TimetableSlotApi[] = [
  // Example data - replace with actual parsed data from your Excel file
  // Format: department, year, section, day_of_week, period, start_time, end_time, subject_code, subject_name, room_id, faculty_name, is_lab
  
  // Monday
  { id: '1', department: 'AI', year: 1, section: 'A', day_of_week: 1, period: 1, start_time: '09:00:00', end_time: '09:50:00', subject_code: 'MAT101', subject_name: 'Mathematics', room_id: 'R101', faculty_name: 'Dr. Smith', is_lab: false },
  { id: '2', department: 'AI', year: 1, section: 'A', day_of_week: 1, period: 3, start_time: '10:50:00', end_time: '11:40:00', subject_code: 'CS101', subject_name: 'Computer Programming', room_id: 'LAB1', faculty_name: 'Mr. Johnson', is_lab: true },
  
  // Tuesday
  { id: '3', department: 'AI', year: 1, section: 'A', day_of_week: 2, period: 2, start_time: '09:50:00', end_time: '10:40:00', subject_code: 'PHY101', subject_name: 'Physics', room_id: 'R102', faculty_name: 'Dr. Williams', is_lab: false },
  { id: '4', department: 'AI', year: 1, section: 'A', day_of_week: 2, period: 5, start_time: '13:30:00', end_time: '14:20:00', subject_code: 'CS102', subject_name: 'Data Structures', room_id: 'LAB2', faculty_name: 'Ms. Davis', is_lab: true },
  
  // Wednesday
  { id: '5', department: 'AI', year: 1, section: 'A', day_of_week: 3, period: 1, start_time: '09:00:00', end_time: '09:50:00', subject_code: 'ENG101', subject_name: 'English', room_id: 'R103', faculty_name: 'Mrs. Brown', is_lab: false },
  { id: '6', department: 'AI', year: 1, section: 'A', day_of_week: 3, period: 4, start_time: '11:40:00', end_time: '12:30:00', subject_code: 'CS103', subject_name: 'Database Systems', room_id: 'LAB1', faculty_name: 'Mr. Wilson', is_lab: true },
  
  // Thursday
  { id: '7', department: 'AI', year: 1, section: 'A', day_of_week: 4, period: 2, start_time: '09:50:00', end_time: '10:40:00', subject_code: 'MAT102', subject_name: 'Statistics', room_id: 'R104', faculty_name: 'Dr. Taylor', is_lab: false },
  { id: '8', department: 'AI', year: 1, section: 'A', day_of_week: 4, period: 6, start_time: '14:20:00', end_time: '15:10:00', subject_code: 'CS104', subject_name: 'Algorithms', room_id: 'LAB3', faculty_name: 'Mr. Anderson', is_lab: true },
  
  // Friday
  { id: '9', department: 'AI', year: 1, section: 'A', day_of_week: 5, period: 1, start_time: '09:00:00', end_time: '09:50:00', subject_code: 'CS105', subject_name: 'Operating Systems', room_id: 'R105', faculty_name: 'Dr. Martinez', is_lab: false },
  { id: '10', department: 'AI', year: 1, section: 'A', day_of_week: 5, period: 3, start_time: '10:50:00', end_time: '11:40:00', subject_code: 'CS106', subject_name: 'Web Development', room_id: 'LAB2', faculty_name: 'Ms. Garcia', is_lab: true },
  
  // Saturday (if applicable)
  { id: '11', department: 'AI', year: 1, section: 'A', day_of_week: 6, period: 2, start_time: '09:50:00', end_time: '10:40:00', subject_code: 'CS107', subject_name: 'Software Engineering', room_id: 'R106', faculty_name: 'Mr. Lee', is_lab: false },
];
