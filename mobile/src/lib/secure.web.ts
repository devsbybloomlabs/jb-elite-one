// Web build only (testing): sessionStorage, so a token never outlives the tab.
export const secure = {
  get: async (key: string) => window.sessionStorage.getItem(key),
  set: async (key: string, value: string) => window.sessionStorage.setItem(key, value),
  remove: async (key: string) => window.sessionStorage.removeItem(key),
};
