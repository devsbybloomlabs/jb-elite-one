// Session token: Keychain / Keystore on phones. Readable after the first unlock, so the background location task
// (MOB-06) can send points while the phone is locked.
import * as SecureStore from "expo-secure-store";

const opts: SecureStore.SecureStoreOptions = { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK };

export const secure = {
  get: (key: string) => SecureStore.getItemAsync(key, opts),
  set: (key: string, value: string) => SecureStore.setItemAsync(key, value, opts),
  remove: (key: string) => SecureStore.deleteItemAsync(key, opts),
};
