// Web build (used for browser testing): localStorage.
export const storage = {
  get: async (key: string) => window.localStorage.getItem(key),
  set: async (key: string, value: string) => window.localStorage.setItem(key, value),
  remove: async (key: string) => window.localStorage.removeItem(key),
  keys: async (): Promise<string[]> => Object.keys(window.localStorage),
};
