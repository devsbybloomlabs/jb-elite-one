import type { ExpoConfig } from "expo/config";

// PLACEHOLDER: app name, bundle ids and store listing until JB Elite confirms them (MOB-01, MOB-02;
// docs/CLIENT-BLOCKERS.md). Builds run on EAS under Bloom DevLabs' accounts.
const config: ExpoConfig = {
  name: "JB Elite One",
  slug: "jb-elite-one",
  scheme: "jbelite",
  version: "0.9.0",
  orientation: "portrait",
  icon: "./assets/icon.png",
  userInterfaceStyle: "dark",
  backgroundColor: "#0A0A0B",
  ios: {
    bundleIdentifier: "com.bloomdevlabs.jbelite",
    supportsTablet: false,
    infoPlist: {
      NSCameraUsageDescription: "Take check-in photos, job photos and receipt pictures.",
      NSMicrophoneUsageDescription: "Record visit meetings, only when you start a recording and the customer agrees.",
      NSLocationWhenInUseUsageDescription: "Check in at customer sites and jobs.",
      NSLocationAlwaysAndWhenInUseUsageDescription:
        "Share your location with dispatch while you are at work, only after you agree in the app.",
      UIBackgroundModes: ["location", "remote-notification"],
    },
  },
  android: {
    package: "com.bloomdevlabs.jbelite",
    adaptiveIcon: { backgroundColor: "#FFFFFF", foregroundImage: "./assets/android-icon-foreground.png" },
    permissions: [
      "CAMERA", "RECORD_AUDIO", "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION", "ACCESS_BACKGROUND_LOCATION",
      "FOREGROUND_SERVICE", "FOREGROUND_SERVICE_LOCATION", "POST_NOTIFICATIONS",
    ],
  },
  web: { favicon: "./assets/favicon.png", output: "single" },
  plugins: [
    // one web bundle: the web build is the offline test harness, and lazy route chunks cannot load offline
    ["expo-router", { asyncRoutes: { web: false, default: false } }],
    "expo-secure-store",
    ["expo-audio", { microphonePermission: "Record visit meetings, only when you start a recording and the customer agrees." }],
    "expo-sqlite",
    "expo-image",
    ["expo-location", {
      locationAlwaysAndWhenInUsePermission: "Share your location with dispatch while you are at work, only after you agree in the app.",
      isAndroidBackgroundLocationEnabled: true,
      isAndroidForegroundServiceEnabled: true,
    }],
    ["expo-image-picker", { cameraPermission: "Take check-in photos, job photos and receipt pictures." }],
    ["expo-notifications", { color: "#1F99DD" }],
  ],
  extra: {
    // EAS project id goes here once the app is created under Bloom's Expo account (needed for push tokens).
    eas: { projectId: process.env.EAS_PROJECT_ID },
  },
};

export default config;
