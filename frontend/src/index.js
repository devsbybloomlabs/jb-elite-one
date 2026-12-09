import React from "react";
import ReactDOM from "react-dom/client";
import "./index.css";
import App from "./App";
import { registerServiceWorker } from "@/lib/offline";
import { startEffects } from "@/lib/effects";

// Motion and effects (P21 H1): public/index.html already set html[data-effects]; this keeps it in step (OS setting,
// other tabs, the frame probe) before anything renders.
startEffects();
registerServiceWorker();

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
