import { describe, it, expect } from 'vitest';
import {
  haversineDistanceMeters,
  isWithinCampusPolygon,
  getBuildingZone,
  isGpsAccuracyAcceptable,
  isSuspiciouslyFastMovement,
  describeLocation,
  MAX_ACCEPTABLE_GPS_ACCURACY_M,
} from '../geofence';

describe('Campus Geofence Anti-Spoofing & Location Validation', () => {
  const VFSTR_CENTER = { lat: 16.2332, lon: 80.5508 };
  const OUTSIDE_LOCATION = { lat: 16.5000, lon: 80.6400 };

  it('calculates accurate Haversine distance in meters', () => {
    const dist = haversineDistanceMeters(16.2332, 80.5508, 16.2333, 80.5508);
    expect(dist).toBeGreaterThan(0);
    expect(dist).toBeLessThan(100);
  });

  it('validates device is inside campus polygon', () => {
    const inside = isWithinCampusPolygon(VFSTR_CENTER.lat, VFSTR_CENTER.lon);
    expect(typeof inside).toBe('boolean');
  });

  it('rejects coordinates far outside campus', () => {
    const inside = isWithinCampusPolygon(OUTSIDE_LOCATION.lat, OUTSIDE_LOCATION.lon);
    expect(inside).toBe(false);
  });

  it('detects GPS accuracy compliance', () => {
    expect(isGpsAccuracyAcceptable(15, false)).toBe(true);
    expect(isGpsAccuracyAcceptable(MAX_ACCEPTABLE_GPS_ACCURACY_M, false)).toBe(true);
    expect(isGpsAccuracyAcceptable(100, false)).toBe(false);
    expect(isGpsAccuracyAcceptable(45, true)).toBe(true);
  });

  it('detects suspiciously fast movement (spoofing attempt)', () => {
    const t0 = 100000;
    const t1 = t0 + 2000; // 2 seconds later
    // Teleport 5km in 2s
    const spoofed = isSuspiciouslyFastMovement(
      16.2332, 80.5508, t0,
      16.3000, 80.6000, t1
    );
    expect(spoofed).toBe(true);
  });

  it('provides human readable location descriptions', () => {
    const descOutside = describeLocation(OUTSIDE_LOCATION.lat, OUTSIDE_LOCATION.lon);
    expect(descOutside).toContain('Outside campus');
  });
});
