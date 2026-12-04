// The background location task (MOB-06). Defined at module top level and imported by the root layout, so it is
// registered before any screen mounts (a background launch mounts no components).
import * as TaskManager from "expo-task-manager";
import type { LocationObject } from "expo-location";
import { Platform } from "react-native";
import { handleLocations, LOCATION_TASK } from "./tracking";

if (Platform.OS !== "web" && !TaskManager.isTaskDefined(LOCATION_TASK)) {
  TaskManager.defineTask(LOCATION_TASK, async ({ data, error }) => {
    if (error) return;
    const locations = (data as { locations?: LocationObject[] } | undefined)?.locations ?? [];
    if (locations.length) await handleLocations(locations);
  });
}
