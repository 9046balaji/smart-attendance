/**
 * geofence.ts
 *
 * Campus geofence utilities for attendance location validation.
 * Vignan's Foundation for Science, Technology & Research (VFSTR)
 * Vadlamudi, Guntur – 522213, Andhra Pradesh
 *
 * Three-tier validation system:
 *   Tier 1 – Campus polygon   : Is the device inside the campus boundary?
 *   Tier 2 – Building zone    : Which named block is the device in?
 *   Tier 3 – Classroom zone   : Is the device in the correct classroom?
 *                               (GPS + optional WiFi BSSID for indoor accuracy)
 *
 * All coordinates verified via Google Maps Places API (May 2026).
 * GPS coordinates reference WGS-84; distances use the Haversine formula.
 *
 * ─────────────────────────────────────────────────────────────────
 * IMPORTANT: GPS alone cannot reliably distinguish individual
 * classrooms on the same floor of a building — indoor accuracy
 * is typically 10–50 m.  Tier 3 therefore supports an optional
 * wifiBssid field so the app can cross-check the WiFi access
 * point the student is connected to.  See ClassroomZone below.
 * ─────────────────────────────────────────────────────────────────
 */

// ─── Constants ────────────────────────────────────────────────────────────────

const EARTH_RADIUS_M = 6_371_000;

/**
 * Maximum acceptable GPS horizontal accuracy (metres).
 * Reject positions with larger reported uncertainty to prevent drift-based
 * spoofing and weak-signal false-positives.
 */
export const MAX_ACCEPTABLE_GPS_ACCURACY_M = 30;

/**
 * Default radius used for building-zone checks when none is specified.
 * A typical Vignan block footprint fits within ~45 m of its centroid.
 */
export const DEFAULT_BUILDING_RADIUS_M = 45;

/**
 * Default radius used for classroom-zone GPS checks.
 * GPS can resolve ~15 m outdoors; indoors allow 20 m before requiring WiFi.
 */
export const DEFAULT_CLASSROOM_GPS_RADIUS_M = 20;


// ─── Campus Boundary (Tier 1) – Polygon ───────────────────────────────────────

/**
 * Tight polygon boundary for the VFSTR academic campus (~42 acres).
 *
 * Vertices listed in clockwise order as [lat, lon].
 * Derived from Google Maps satellite imagery + verified Places API coordinates.
 *
 * NOTE: Vignan LARA Institute (16.2316, 80.5539) is a separate affiliated
 * campus and is intentionally EXCLUDED from this boundary.
 *
 * To update, trace the campus wall on Google Maps → record each corner as
 * [lat, lon] in clockwise order and replace this array.
 */
export const CAMPUS_BOUNDARY_POLYGON: ReadonlyArray<readonly [number, number]> = [
  // Starting at the main gate (NH-16 / Guntur–Tenali Hwy, western side)
  [16.2348, 80.5465],   // NW corner – north of main gate
  [16.2352, 80.5480],   // North entrance / highway frontage
  [16.2352, 80.5510],   // NE section – north of VFSTR admin block
  [16.2348, 80.5530],   // North of auditorium / tennis court area
  [16.2335, 80.5540],   // East boundary – tennis courts east edge
  [16.2315, 80.5535],   // SE corner – south of playground
  [16.2295, 80.5520],   // South boundary – below Pharmacy College
  [16.2288, 80.5490],   // SW section
  [16.2295, 80.5465],   // SW corner near highway
  [16.2310, 80.5462],   // Western boundary south
  [16.2335, 80.5462],   // Western boundary central
  [16.2348, 80.5465],   // Close polygon back to NW corner
] as const;

/**
 * Legacy anchor-point array kept for backward compatibility.
 * Prefer isWithinCampusPolygon() for new code.
 *
 * All six original points PLUS verified additions from Google Maps:
 *   – Auditorium (east)
 *   – Playground (east)
 *   – Tennis courts (east)
 *   – Pharmacy College (south)
 *   – Northern block (Vignan Online)
 */
export const CAMPUS_ANCHOR_POINTS: ReadonlyArray<readonly [number, number]> = [
  // ── Core academic spine (verified Google Places API) ──
  [16.232956, 80.547530],  // A Block (admin gate side)
  [16.232237, 80.548662],  // H Block (ECE + EEE + IT Lab)
  [16.233203, 80.548430],  // NTR-Vignan Library
  [16.232618, 80.550360],  // N Block
  [16.233550, 80.550728],  // U Block / Aryabhatta (Mech + Civil)
  [16.233375, 80.550908],  // VFSTR Main Building (Admin + classrooms)
  [16.234579, 80.551070],  // Vignan Online / North Dept Block
  // ── Eastern campus (MISSING from original file) ──
  [16.233696, 80.551617],  // Auditorium
  [16.232367, 80.552036],  // Playground / Sports Ground
  [16.233919, 80.552519],  // Tennis Courts
  // ── Southern campus ──
  [16.231660, 80.549176],  // Canteen
  [16.230643, 80.550553],  // Vignan Pharmacy College
] as const;

/** Fallback radius used with anchor-point checks (metres). */
export const GEOFENCE_RADIUS_METERS = 100; // tightened from 150 m


// ─── Building Zones (Tier 2) ──────────────────────────────────────────────────

export type BuildingId =
  | 'A_BLOCK'
  | 'H_BLOCK'
  | 'N_BLOCK'
  | 'U_BLOCK'
  | 'VFSTR_MAIN'
  | 'NORTH_BLOCK'
  | 'LIBRARY'
  | 'AUDITORIUM'
  | 'PHARMACY'
  | 'CANTEEN'
  | 'PLAYGROUND'
  | 'TENNIS_COURTS';

export interface BuildingZone {
  readonly id: BuildingId;
  /** Human-readable name shown in UI / logs */
  readonly name: string;
  /** Departments / functions housed here */
  readonly departments: readonly string[];
  /** Centroid lat */
  readonly lat: number;
  /** Centroid lon */
  readonly lon: number;
  /** Radius (m) around centroid that counts as "inside this building" */
  readonly radiusMeters: number;
  /** Number of floors (informational) */
  readonly floors?: number;
  /** Approximate classroom count (informational) */
  readonly classroomCount?: number;
}

/**
 * All named building / zone definitions for VFSTR.
 * Coordinates are Google Maps Places API centroids (May 2026).
 */
export const BUILDING_ZONES: ReadonlyArray<BuildingZone> = [
  {
    id: 'A_BLOCK',
    name: 'A Block',
    departments: ['Administration', 'Management', 'Humanities & Sciences'],
    lat: 16.232956,
    lon: 80.547530,
    radiusMeters: 40,
    floors: 4,
  },
  {
    id: 'H_BLOCK',
    name: 'H Block',
    departments: ['ECE', 'EEE', 'Information Technology Lab', 'Seminar Hall'],
    lat: 16.232237,
    lon: 80.548662,
    radiusMeters: 45,
    floors: 3,
    classroomCount: 18,
  },
  {
    id: 'N_BLOCK',
    name: 'N Block',
    departments: ['CSE', 'Computing'],
    lat: 16.232618,
    lon: 80.550360,
    radiusMeters: 40,
    floors: 4,
    classroomCount: 20,
  },
  {
    id: 'U_BLOCK',
    name: 'U Block (Aryabhatta Block)',
    departments: ['Mechanical Engineering', 'Civil Engineering', 'Centre of Excellence – Composites'],
    lat: 16.233550,
    lon: 80.550728,
    radiusMeters: 45,
    floors: 4,
    classroomCount: 16,
  },
  {
    id: 'VFSTR_MAIN',
    name: 'VFSTR Main Building',
    departments: ['Administration', 'Examinations', 'Finance', 'General Classrooms'],
    lat: 16.233375,
    lon: 80.550908,
    radiusMeters: 50,
    floors: 5,
    classroomCount: 30,
  },
  {
    id: 'NORTH_BLOCK',
    name: 'North Block (Vignan Online / Dept Block)',
    departments: ['Online Programs', 'Research Scholars', 'Faculty Offices'],
    lat: 16.234579,
    lon: 80.551070,
    radiusMeters: 35,
    floors: 3,
  },
  {
    id: 'LIBRARY',
    name: 'NTR-Vignan Library',
    departments: ['Library', 'Digital Library', 'Reading Hall'],
    lat: 16.233203,
    lon: 80.548430,
    radiusMeters: 40,
    floors: 3,
  },
  {
    id: 'AUDITORIUM',
    name: 'Vignan University Auditorium',
    departments: ['Events', 'Convocation', 'Cultural Fests'],
    lat: 16.233696,
    lon: 80.551617,
    radiusMeters: 35,
    floors: 1,
  },
  {
    id: 'PHARMACY',
    name: 'Vignan Pharmacy College',
    departments: ['Pharmacy', 'Pharmaceutical Sciences'],
    lat: 16.230643,
    lon: 80.550553,
    radiusMeters: 45,
    floors: 3,
    classroomCount: 12,
  },
  {
    id: 'CANTEEN',
    name: 'Vignan Canteen',
    departments: ['Food Court'],
    lat: 16.231660,
    lon: 80.549176,
    radiusMeters: 30,
    floors: 1,
  },
  {
    id: 'PLAYGROUND',
    name: 'Playground & Sports Ground',
    departments: ['Sports', '400 m Athletic Track', 'Cricket', 'Football', 'Volleyball'],
    lat: 16.232367,
    lon: 80.552036,
    radiusMeters: 80,
  },
  {
    id: 'TENNIS_COURTS',
    name: 'Tennis & Lawn Courts',
    departments: ['Sports', 'Tennis', 'Basketball'],
    lat: 16.233919,
    lon: 80.552519,
    radiusMeters: 45,
  },
] as const;


// ─── Classroom Zones (Tier 3) ─────────────────────────────────────────────────

/**
 * Validation modes for a classroom zone.
 *
 * 'GPS_ONLY'      – Pure Haversine check (outdoor / ground-floor rooms).
 * 'WIFI_REQUIRED' – GPS check AND the device must be connected to the
 *                   specified WiFi BSSID (indoor rooms where GPS drifts).
 * 'WIFI_PREFERRED'– GPS check; WiFi BSSID strengthens confidence but is
 *                   not mandatory (transition / stairwell areas).
 */
export type ClassroomValidationMode = 'GPS_ONLY' | 'WIFI_REQUIRED' | 'WIFI_PREFERRED';

export interface ClassroomZone {
  /** Unique room identifier matching your timetable DB, e.g. "H-201" */
  readonly roomId: string;
  /** Display name, e.g. "H Block – Room 201" */
  readonly name: string;
  readonly buildingId: BuildingId;
  /** Floor (0 = ground) */
  readonly floor: number;
  /** Approximate GPS centroid of the room */
  readonly lat: number;
  readonly lon: number;
  /** GPS search radius (m) – keep ≤ 20 m for indoor rooms */
  readonly gpsRadiusMeters: number;
  readonly validationMode: ClassroomValidationMode;
  /**
   * BSSID (MAC address) of the WiFi access point mounted in or nearest
   * to this room, in the format "AA:BB:CC:DD:EE:FF".
   * Required when validationMode is 'WIFI_REQUIRED' or 'WIFI_PREFERRED'.
   *
   * How to obtain: ask your IT department to export the AP inventory,
   * or use a WiFi analyser app inside each room to read the BSSID.
   * The campus 1 Gbps WiFi network has per-block APs — each floor
   * typically has 1–2 APs.
   */
  readonly wifiBssid?: string;
  /**
   * Acceptable RSSI threshold (dBm).  Signal weaker than this (more negative)
   * is treated as "not connected to this AP".  Default: -75 dBm.
   */
  readonly minRssiDbm?: number;
}

/**
 * Example classroom zone definitions for H Block.
 *
 * !! IMPORTANT !!
 * The GPS coordinates below are ESTIMATED from the building centroid
 * with floor offsets.  GPS does not change with floor number, so
 * floors 1+ MUST use 'WIFI_REQUIRED' mode.
 *
 * Replace wifiBssid values with real AP MAC addresses from your IT team.
 * You can discover them with `iw dev wlan0 scan` (Linux) or a WiFi analyser
 * app on Android/iOS while standing in each room.
 */
export const H_BLOCK_CLASSROOMS: ReadonlyArray<ClassroomZone> = [
  {
    roomId: 'H-101',
    name: 'H Block – Room 101 (Ground Floor, ECE Lab)',
    buildingId: 'H_BLOCK',
    floor: 0,
    lat: 16.232200,
    lon: 80.548650,
    gpsRadiusMeters: 18,
    validationMode: 'GPS_ONLY',       // Ground floor – GPS usable
  },
  {
    roomId: 'H-102',
    name: 'H Block – Room 102 (Ground Floor)',
    buildingId: 'H_BLOCK',
    floor: 0,
    lat: 16.232270,
    lon: 80.548700,
    gpsRadiusMeters: 18,
    validationMode: 'GPS_ONLY',
  },
  {
    roomId: 'H-201',
    name: 'H Block – Room 201 (1st Floor)',
    buildingId: 'H_BLOCK',
    floor: 1,
    lat: 16.232237,
    lon: 80.548662,   // Same GPS centroid as building – floor offset invisible to GPS
    gpsRadiusMeters: 20,
    validationMode: 'WIFI_REQUIRED',  // MUST validate via AP
    wifiBssid: 'AA:BB:CC:11:22:33',   // ← Replace with real BSSID from IT team
    minRssiDbm: -75,
  },
  {
    roomId: 'H-202',
    name: 'H Block – Room 202 (1st Floor)',
    buildingId: 'H_BLOCK',
    floor: 1,
    lat: 16.232237,
    lon: 80.548662,
    gpsRadiusMeters: 20,
    validationMode: 'WIFI_REQUIRED',
    wifiBssid: 'AA:BB:CC:11:22:34',   // ← Replace
    minRssiDbm: -75,
  },
  {
    roomId: 'H-301',
    name: 'H Block – Seminar Hall (2nd Floor)',
    buildingId: 'H_BLOCK',
    floor: 2,
    lat: 16.232237,
    lon: 80.548662,
    gpsRadiusMeters: 20,
    validationMode: 'WIFI_REQUIRED',
    wifiBssid: 'AA:BB:CC:11:22:35',   // ← Replace
    minRssiDbm: -70,
  },
];

/**
 * Master classroom registry.
 * Add arrays for every block (N_BLOCK_CLASSROOMS, U_BLOCK_CLASSROOMS, etc.)
 * and spread them here.
 *
 * Example (uncomment when you have real BSSIDs):
 *   export const ALL_CLASSROOMS = [
 *     ...H_BLOCK_CLASSROOMS,
 *     ...N_BLOCK_CLASSROOMS,
 *     ...U_BLOCK_CLASSROOMS,
 *     ...VFSTR_MAIN_CLASSROOMS,
 *   ];
 */
export const ALL_CLASSROOMS: ReadonlyArray<ClassroomZone> = [
  ...H_BLOCK_CLASSROOMS,
  // ...N_BLOCK_CLASSROOMS,
  // ...U_BLOCK_CLASSROOMS,
  // ...VFSTR_MAIN_CLASSROOMS,
  // ...PHARMACY_CLASSROOMS,
];


// ─── Core Math Utilities ──────────────────────────────────────────────────────

/**
 * Returns the great-circle distance in metres between two WGS-84 coordinates
 * using the Haversine formula.
 */
export function haversineDistanceMeters(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number,
): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return EARTH_RADIUS_M * 2 * Math.asin(Math.sqrt(a));
}

/**
 * Ray-casting point-in-polygon test (2-D, flat-earth approximation).
 * Suitable for campus-scale polygons (< 5 km across).
 *
 * @param lat       Point latitude
 * @param lon       Point longitude
 * @param polygon   Array of [lat, lon] vertices (open or closed ring)
 * @returns         true if the point lies inside the polygon
 */
export function isPointInPolygon(
  lat: number,
  lon: number,
  polygon: ReadonlyArray<readonly [number, number]>,
): boolean {
  const n = polygon.length;
  let inside = false;
  for (let i = 0, j = n - 1; i < n; j = i++) {
    const [yi, xi] = polygon[i];
    const [yj, xj] = polygon[j];
    const intersects =
      yi > lon !== yj > lon &&
      lat < ((xj - xi) * (lon - yi)) / (yj - yi) + xi;
    if (intersects) inside = !inside;
  }
  return inside;
}


// ─── Tier 1 – Campus-level checks ─────────────────────────────────────────────

/**
 * Primary campus check.
 * Returns true when the coordinate lies within CAMPUS_BOUNDARY_POLYGON.
 *
 * This is the gate that blocks all non-campus devices.  Call this first
 * before any building or classroom check.
 */
export function isWithinCampusPolygon(lat: number, lon: number): boolean {
  return isPointInPolygon(lat, lon, CAMPUS_BOUNDARY_POLYGON);
}

/**
 * Returns the distance (metres) to the nearest campus anchor point.
 * Used for legacy / fallback flows.
 */
export function distanceToNearestCampusAnchor(lat: number, lon: number): number {
  return Math.min(
    ...CAMPUS_ANCHOR_POINTS.map(([aLat, aLon]) =>
      haversineDistanceMeters(lat, lon, aLat, aLon),
    ),
  );
}

/**
 * Fallback campus check using anchor-point circles.
 * Prefer isWithinCampusPolygon(); use this only if the polygon check is
 * unavailable (e.g. very old devices).
 */
export function isWithinCampusFallback(
  lat: number,
  lon: number,
  radiusMeters = GEOFENCE_RADIUS_METERS,
): boolean {
  return CAMPUS_ANCHOR_POINTS.some(
    ([aLat, aLon]) =>
      haversineDistanceMeters(lat, lon, aLat, aLon) <= radiusMeters,
  );
}


// ─── Tier 2 – Building-level checks ───────────────────────────────────────────

/**
 * Returns the building zone the coordinate falls inside, or null if none.
 */
export function getBuildingZone(
  lat: number,
  lon: number,
): BuildingZone | null {
  for (const zone of BUILDING_ZONES) {
    const r = zone.radiusMeters ?? DEFAULT_BUILDING_RADIUS_M;
    if (haversineDistanceMeters(lat, lon, zone.lat, zone.lon) <= r) {
      return zone;
    }
  }
  return null;
}

/**
 * Returns true when the coordinate is inside the specified building zone.
 */
export function isWithinBuilding(
  lat: number,
  lon: number,
  buildingId: BuildingId,
): boolean {
  const zone = BUILDING_ZONES.find((z) => z.id === buildingId);
  if (!zone) return false;
  const r = zone.radiusMeters ?? DEFAULT_BUILDING_RADIUS_M;
  return haversineDistanceMeters(lat, lon, zone.lat, zone.lon) <= r;
}


// ─── Tier 3 – Classroom-level checks ─────────────────────────────────────────

export interface ClassroomCheckInput {
  lat: number;
  lon: number;
  /** Horizontal accuracy reported by the device (metres). Required. */
  gpsAccuracyMeters: number;
  /**
   * BSSID of the WiFi access point the device is currently associated with.
   * Obtain via:
   *   Android: WifiInfo.getBSSID()
   *   iOS    : CNCopyCurrentNetworkInfo(kCNNetworkInfoKeyBSSID) (entitlement needed)
   *   Web    : Not available from browsers; use a native app.
   */
  connectedBssid?: string;
  /**
   * RSSI of the connected AP (dBm, typically –30 to –90).
   * Obtain via:
   *   Android: WifiInfo.getRssi()
   *   iOS    : Not directly exposed; proxy via NEHotspotNetwork (limited).
   */
  rssiDbm?: number;
}

export type ClassroomCheckResult =
  | { allowed: true; roomId: string; method: 'GPS' | 'WIFI' | 'GPS+WIFI' }
  | { allowed: false; reason: string };

/**
 * Full classroom-level validation.
 *
 * Algorithm:
 *   1. Reject if GPS accuracy > MAX_ACCEPTABLE_GPS_ACCURACY_M.
 *   2. Find the ClassroomZone with roomId === targetRoomId.
 *   3. Check GPS distance to room centroid.
 *   4. For WIFI_REQUIRED / WIFI_PREFERRED modes also validate BSSID + RSSI.
 *   5. Return a typed result with the validation method used.
 *
 * @param input        Device location + WiFi info
 * @param targetRoomId Room the student claims to be in (from timetable)
 */
export function checkClassroomAccess(
  input: ClassroomCheckInput,
  targetRoomId: string,
): ClassroomCheckResult {
  // Step 1 – GPS quality gate
  if (input.gpsAccuracyMeters > MAX_ACCEPTABLE_GPS_ACCURACY_M) {
    return {
      allowed: false,
      reason: `GPS accuracy ${input.gpsAccuracyMeters.toFixed(1)} m exceeds the ${MAX_ACCEPTABLE_GPS_ACCURACY_M} m threshold. Move to an open area or wait for a better fix.`,
    };
  }

  // Step 2 – Find zone
  const room = ALL_CLASSROOMS.find((c) => c.roomId === targetRoomId);
  if (!room) {
    return {
      allowed: false,
      reason: `Room "${targetRoomId}" is not registered in the geofence database.`,
    };
  }

  const gpsRadius = room.gpsRadiusMeters ?? DEFAULT_CLASSROOM_GPS_RADIUS_M;
  const distM = haversineDistanceMeters(input.lat, input.lon, room.lat, room.lon);
  const gpsOk = distM <= gpsRadius;

  // Step 3 – GPS-only mode
  if (room.validationMode === 'GPS_ONLY') {
    if (gpsOk) return { allowed: true, roomId: room.roomId, method: 'GPS' };
    return {
      allowed: false,
      reason: `You are ${distM.toFixed(1)} m from ${room.name} (limit ${gpsRadius} m). Move closer.`,
    };
  }

  // Step 4 – WiFi validation
  const wifiOk = validateWifi(input, room);

  if (room.validationMode === 'WIFI_REQUIRED') {
    if (!gpsOk) {
      return {
        allowed: false,
        reason: `GPS places you ${distM.toFixed(1)} m from ${room.name} (limit ${gpsRadius} m).`,
      };
    }
    if (!wifiOk) {
      return {
        allowed: false,
        reason: `WiFi validation failed for ${room.name}. Connect to the classroom WiFi access point.`,
      };
    }
    return { allowed: true, roomId: room.roomId, method: 'GPS+WIFI' };
  }

  // WIFI_PREFERRED – GPS is sufficient; WiFi upgrades confidence
  if (gpsOk) {
    return {
      allowed: true,
      roomId: room.roomId,
      method: wifiOk ? 'GPS+WIFI' : 'GPS',
    };
  }
  // GPS failed but WiFi passes (student near a window / stairwell)
  if (wifiOk) {
    return { allowed: true, roomId: room.roomId, method: 'WIFI' };
  }
  return {
    allowed: false,
    reason: `Neither GPS (${distM.toFixed(1)} m from ${room.name}) nor WiFi validation passed.`,
  };
}

/** Internal WiFi helper. */
function validateWifi(
  input: ClassroomCheckInput,
  room: ClassroomZone,
): boolean {
  if (!room.wifiBssid || !input.connectedBssid) return false;
  const bssidMatch =
    input.connectedBssid.toLowerCase() === room.wifiBssid.toLowerCase();
  if (!bssidMatch) return false;
  // Check signal strength if both values are available
  if (input.rssiDbm !== undefined && room.minRssiDbm !== undefined) {
    return input.rssiDbm >= room.minRssiDbm;
  }
  return true;
}


// ─── Composite Attendance Gate ────────────────────────────────────────────────

export type AttendanceCheckResult =
  | {
    allowed: true;
    tier: 1 | 2 | 3;
    buildingId?: BuildingId;
    classroomResult?: ClassroomCheckResult & { allowed: true };
  }
  | { allowed: false; tier: 1 | 2 | 3; reason: string };

/**
 * Single entry-point for the attendance app.
 *
 * Runs all three tiers in sequence:
 *   Tier 1 – Must be inside campus polygon.
 *   Tier 2 – Must be inside the correct building (if buildingId supplied).
 *   Tier 3 – Must be inside the correct classroom (if roomId supplied).
 *
 * @param input         Device location + WiFi
 * @param buildingId    Expected building from timetable (optional)
 * @param roomId        Expected room from timetable (optional)
 */
export function checkAttendanceAllowed(
  input: ClassroomCheckInput,
  buildingId?: BuildingId,
  roomId?: string,
): AttendanceCheckResult {
  // ── Tier 1: Campus boundary ──────────────────────────────────────────────
  const inCampus = isWithinCampusPolygon(input.lat, input.lon);
  if (!inCampus) {
    // Fallback for edge cases near the polygon boundary
    const fallback = isWithinCampusFallback(input.lat, input.lon);
    if (!fallback) {
      return {
        allowed: false,
        tier: 1,
        reason: 'You are outside the VFSTR campus boundary. Move onto campus to mark attendance.',
      };
    }
  }

  // ── Tier 2: Building zone ─────────────────────────────────────────────────
  if (buildingId) {
    const inBuilding = isWithinBuilding(input.lat, input.lon, buildingId);
    if (!inBuilding) {
      const actual = getBuildingZone(input.lat, input.lon);
      const actualName = actual ? actual.name : 'an unregistered location';
      const expected = BUILDING_ZONES.find((z) => z.id === buildingId)?.name ?? buildingId;
      return {
        allowed: false,
        tier: 2,
        reason: `Your timetable shows class in ${expected}, but you appear to be at ${actualName}. Move to the correct building.`,
      };
    }
  }

  // ── Tier 3: Classroom zone ────────────────────────────────────────────────
  if (roomId) {
    const classResult = checkClassroomAccess(input, roomId);
    if (!classResult.allowed) {
      return { allowed: false, tier: 3, reason: classResult.reason };
    }
    return {
      allowed: true,
      tier: 3,
      buildingId,
      classroomResult: classResult,
    };
  }

  // Tier 1 or Tier 2 pass, no room required
  const building = buildingId
    ? BUILDING_ZONES.find((z) => z.id === buildingId)
    : getBuildingZone(input.lat, input.lon);
  return {
    allowed: true,
    tier: buildingId ? 2 : 1,
    buildingId: building?.id,
  };
}


// ─── Anti-Spoofing Helpers ────────────────────────────────────────────────────

/**
 * Detects suspiciously fast movement between two GPS fixes that could
 * indicate mock-location spoofing.
 *
 * @param prevLat / prevLon   Previous fix coordinates
 * @param prevTimestamp       Epoch ms of previous fix
 * @param curLat / curLon     Current fix coordinates
 * @param curTimestamp        Epoch ms of current fix
 * @param maxSpeedKmh         Alert threshold (default 15 km/h – jogging pace).
 *                            A student teleporting across campus would far
 *                            exceed this.
 */
export function isSuspiciouslyFastMovement(
  prevLat: number, prevLon: number, prevTimestamp: number,
  curLat: number, curLon: number, curTimestamp: number,
  maxSpeedKmh = 15,
): boolean {
  const dt = (curTimestamp - prevTimestamp) / 1000; // seconds
  if (dt <= 0) return true; // same timestamp or reversed = suspicious
  const distM = haversineDistanceMeters(prevLat, prevLon, curLat, curLon);
  const speedKmh = (distM / dt) * 3.6;
  return speedKmh > maxSpeedKmh;
}

/**
 * Validates that the reported GPS accuracy is realistic for the
 * stated environment (outdoor vs indoor).
 *
 * @param accuracyMeters   Horizontal accuracy reported by device
 * @param indoor           true when in a building; false outdoors
 */
export function isGpsAccuracyAcceptable(
  accuracyMeters: number,
  indoor = false,
): boolean {
  const limit = indoor ? 50 : MAX_ACCEPTABLE_GPS_ACCURACY_M;
  return accuracyMeters <= limit;
}


// ─── Utility / Diagnostics ────────────────────────────────────────────────────

/**
 * Returns a human-readable summary of where a coordinate is on campus,
 * useful for debug logs and admin dashboards.
 */
export function describeLocation(lat: number, lon: number): string {
  const inCampus = isWithinCampusPolygon(lat, lon);
  if (!inCampus) return 'Outside campus boundary';
  const building = getBuildingZone(lat, lon);
  if (building) return `Inside campus – ${building.name}`;
  return 'Inside campus – common area / path';
}