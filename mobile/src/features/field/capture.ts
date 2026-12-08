// Device capture: the current position, a camera photo, a library photo. Native uses expo-location and
// expo-image-picker; on web the picker opens the browser's file input. Errors are shown to the user as text.
import * as ImagePicker from "expo-image-picker";
import * as Location from "expo-location";
import type { FilePart } from "@/lib/api";

export class CaptureError extends Error {}

export type Position = { lat: number; lng: number; accuracy_m: number | null };

/** The phone's position with its accuracy in metres. Fails clearly when location is off or no fix arrives. */
export async function currentPosition(): Promise<Position> {
  const perm = await Location.requestForegroundPermissionsAsync();
  if (!perm.granted) throw new CaptureError("Location is off for JB Elite. Turn it on in Settings to check in.");
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new CaptureError("No GPS fix yet. Move somewhere with a clear view of the sky and try again.")), 20000);
  });
  try {
    const pos = await Promise.race([Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High }), timeout]);
    return { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy_m: pos.coords.accuracy ?? null };
  } finally {
    clearTimeout(timer);
  }
}

/** The last known position, at once and without waiting for GPS (approximate), or null. */
export async function lastKnown(): Promise<Position | null> {
  try {
    const p = await Location.getLastKnownPositionAsync({ maxAge: 10 * 60 * 1000 });
    return p ? { lat: p.coords.latitude, lng: p.coords.longitude, accuracy_m: p.coords.accuracy ?? null } : null;
  } catch {
    return null;
  }
}

function toFile(asset: ImagePicker.ImagePickerAsset, base: string): FilePart {
  return { uri: asset.uri, name: asset.fileName || `${base}.jpg`, type: asset.mimeType || "image/jpeg" };
}

/** Camera photo, or null when the user backs out. */
export async function takePhoto(base = "photo", front = false): Promise<FilePart | null> {
  const perm = await ImagePicker.requestCameraPermissionsAsync();
  if (!perm.granted) throw new CaptureError("Camera is off for JB Elite. Turn it on in Settings to add a photo.");
  const res = await ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.7,
    cameraType: front ? ImagePicker.CameraType.front : ImagePicker.CameraType.back });
  return res.canceled || !res.assets[0] ? null : toFile(res.assets[0], base);
}

/** Photo from the library (receipts), or null when the user backs out. */
export async function pickPhoto(base = "receipt"): Promise<FilePart | null> {
  const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!perm.granted) throw new CaptureError("Photos are off for JB Elite. Turn them on in Settings to choose a receipt.");
  const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.7 });
  return res.canceled || !res.assets[0] ? null : toFile(res.assets[0], base);
}
