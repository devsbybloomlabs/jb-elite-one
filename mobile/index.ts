// App entry. The background location task (MOB-06) must be defined before anything else loads: a background launch
// runs this bundle without mounting any screen, so defining it in a layout would be too late.
import "./src/features/location/task";
import "expo-router/entry";
