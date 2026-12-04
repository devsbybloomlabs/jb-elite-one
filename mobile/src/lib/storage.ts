// Small persistent key-value store for the offline queue and read caches (native: SQLite via expo-sqlite).
import KV from "expo-sqlite/kv-store";

export const storage = {
  get: (key: string): Promise<string | null> => KV.getItem(key),
  set: (key: string, value: string): Promise<void> => KV.setItem(key, value),
  remove: (key: string): Promise<void> => KV.removeItem(key),
  keys: (): Promise<string[]> => KV.getAllKeys(),
};
