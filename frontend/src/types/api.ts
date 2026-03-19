export type Role = 'superadmin' | 'admin' | 'faculty' | 'viewer';

export interface User {
  id: string;
  username: string;
  email: string;
  name: string;
  role: Role;
  isActive: boolean;
}

export interface DashboardStats {
  presentToday: number;
  eventsToday: number;
  activeSessions: number;
  onlineDevices: number;
}

export interface AttendanceEvent {
  id: string;
  studentId: string;
  studentName: string;
  rollNo: string;
  roomId: string;
  sessionId: string;
  timestamp: string;
  confidence: number;
  status: 'Present' | 'Absent' | 'Late';
  source: string;
}

export interface Session {
  id: string;
  roomId: string;
  subject: string;
  section: string;
  startTime: string;
  endTime: string | null;
  status: 'active' | 'completed';
  attendanceCount: number;
}

export interface Student {
  id: string;
  rollNo: string;
  name: string;
  department: string;
  year: number;
  section: string;
  faceEnrolled: boolean;
  photoUrl?: string;
}

export interface Device {
  id: string;
  deviceId: string;
  roomName: string;
  status: 'online' | 'offline';
  lastSeen: string;
  eventsToday: number;
}

export interface AuditLog {
  id: string;
  timestamp: string;
  userId: string;
  userName: string;
  action: string;
  resource: string;
  ipAddress: string;
  details: Record<string, any>;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}