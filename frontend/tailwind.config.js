/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ["class"],
  content: ["./src/**/*.{js,jsx}", "./public/index.html"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Manrope", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      colors: {
        jb: {
          DEFAULT: "#1F99DD",
          soft: "#5BB8EC",
          deep: "#0F5E8C",
        },
        ink: {
          950: "#000000",
          900: "#0A0A0B",
          800: "#131416",
          700: "#1B1D20",
          600: "#26292D",
        },
      },
      borderRadius: { card: "22px" },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
