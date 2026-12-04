export const API_URL = (process.env.EXPO_PUBLIC_API_URL || "http://localhost:8011").replace(/\/+$/, "");
export const API = `${API_URL}/api`;
