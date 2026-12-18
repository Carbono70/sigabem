import { get, write } from "./db";
import type { Mission } from "./contract";
export type DevicePreferences = {
  id: "device";
  configured: boolean;
  gps: boolean;
  compass: boolean;
  orientation: boolean;
  pace: boolean;
  altitude: boolean;
  steps: boolean;
};
export const DEFAULT_DEVICE: DevicePreferences = {
  id: "device",
  configured: false,
  gps: false,
  compass: false,
  orientation: false,
  pace: false,
  altitude: false,
  steps: false,
};
export async function readDevice() {
  return (await get<DevicePreferences>("preferences", "device")) ?? { ...DEFAULT_DEVICE };
}
export async function saveDevice(p: DevicePreferences) {
  await write("preferences", p);
}
export async function permissionState(name: "camera" | "geolocation") {
  try {
    return (await navigator.permissions.query({ name: name as PermissionName })).state;
  } catch {
    return "unknown" as const;
  }
}
export function sensorPolicy(m: Mission, p: DevicePreferences): Mission["collection"] {
  if (!m.collection) return undefined;
  const c = m.collection;
  return { ...c, sensors: { ...c.sensors,
    gps_endpoints: c.sensors.gps_endpoints && p.gps, gps_track: c.sensors.gps_track && p.gps,
    compass: c.sensors.compass && p.compass, orientation: c.sensors.orientation && p.orientation,
    altitude: c.sensors.altitude && p.altitude, pace: c.sensors.pace && p.pace,
    steps: c.sensors.steps && p.steps } };
}

