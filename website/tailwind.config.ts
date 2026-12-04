import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./content/**/*.ts"],
  theme: {
    extend: {
      colors: {
        // Brand: JB blue on black and white.
        jb: {
          DEFAULT: "#1F99DD", // brand blue; use with black text (large text or fills), not as small text on white
          deep: "#0B6BA6", // text-safe blue on white (about 5.8:1)
          soft: "#E8F4FB", // tinted field for alternating sections
        },
        ink: "#0B0C0E",
        steel: "#2A2E34",
        mist: "#F3F5F7",
        muted: "#4A4F57", // secondary text on white (about 8:1)
      },
      fontFamily: {
        sans: [
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
      },
      letterSpacing: {
        display: "-0.03em",
      },
    },
  },
  plugins: [],
};

export default config;
