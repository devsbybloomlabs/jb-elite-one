"use client";

// Loads the hero beams after the page is interactive, and only when they can run cheaply:
// not under reduced motion, not with Save-Data on. Phones animate half as many beams.
// The beams are absolutely positioned, so arriving late shifts nothing.
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

const BackgroundBeams = dynamic(() => import("./BackgroundBeams"), { ssr: false });

export function HeroBeams() {
  const [mode, setMode] = useState<"off" | "phone" | "desktop">("off");
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const saveData = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
    if (reduce || saveData) return;
    setMode(window.matchMedia("(max-width: 767px)").matches ? "phone" : "desktop");
  }, []);
  if (mode === "off") return null;
  return <BackgroundBeams every={mode === "phone" ? 8 : 4} className="beams-fade-in" />;
}
