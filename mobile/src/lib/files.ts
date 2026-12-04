// Photos and recordings waiting in the offline queue are copied out of the camera/recorder cache into the app's
// document folder, which the OS does not clean up, and deleted once the upload has gone through.
import { Directory, File, Paths } from "expo-file-system";

const dir = () => {
  const d = new Directory(Paths.document, "outbox");
  if (!d.exists) d.create({ intermediates: true, idempotent: true });
  return d;
};

export async function keepFile(uri: string, name: string): Promise<string> {
  const src = new File(uri);
  const dest = new File(dir(), `${Date.now()}-${Math.random().toString(36).slice(2)}-${name}`);
  src.copy(dest);
  return dest.uri;
}

export async function dropFile(uri: string): Promise<void> {
  try {
    const f = new File(uri);
    if (f.exists) f.delete();
  } catch {
    // already gone
  }
}

/** False when a queued photo or recording is gone (deleted, or the app's storage was cleared). */
export async function fileReadable(uri: string): Promise<boolean> {
  try {
    return new File(uri).exists;
  } catch {
    return false;
  }
}
