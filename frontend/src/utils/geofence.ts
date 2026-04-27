/**
 * geofence.ts
 *
 * Campus geofence utilities for attendance location validation.
 *
 * Only students/faculty physically present on campus (within GEOFENCE_RADIUS_METERS
 * of any known campus coordinate) are allowed to mark attendance via face recognition.
 */

/** Authorised campus anchor points (lat, lon) */
export const CAMPUS_LOCATIONS: ReadonlyArray<readonly [number, number]> = [
  [16.232381113047342, 80.54866841967524],
  [16.23326820421903,  80.54832393530162],
  [16.230727479197988, 80.55052741129848],
  [16.233406130074854, 80.55091310886696],
  [16.2326263795635,   80.55036652219601],
  [16.234739439587944, 80.5490210596212],
] as const;

/** Allowed distance from any campus anchor (in metres) */
export const GEOFENCE_RADIUS_METERS = 150;

const EARTH_RADIUS_M = 6_371_000;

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
 * Returns the distance (in metres) to the nearest campus anchor.
 */
export function distanceToNearestCampusAnchor(lat: number, lon: number): number {
  return Math.min(
    ...CAMPUS_LOCATIONS.map(([aLat, aLon]) =>
      haversineDistanceMeters(lat, lon, aLat, aLon),
    ),
  );
}

/**
 * Returns true when the given coordinates are within GEOFENCE_RADIUS_METERS
 * of at least one campus anchor point.
 */
export function isWithinCampus(
  lat: number,
  lon: number,
  radiusMeters = GEOFENCE_RADIUS_METERS,
): boolean {
  return CAMPUS_LOCATIONS.some(
    ([aLat, aLon]) =>
      haversineDistanceMeters(lat, lon, aLat, aLon) <= radiusMeters,
  );
}
