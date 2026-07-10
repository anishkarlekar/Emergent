/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ["class"],
  content: ["./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
      colors: {
        base: "#09090B",
        surface: "#121214",
        surfaceHover: "#27272A",
        border: "#27272A",
        borderActive: "#52525B",
        primary: "#E4E4E7",
        muted: "#71717A",
        secondary: "#A1A1AA",
        match: "#34D399",
        alert: "#F87171",
        highlight: "#FACC15",
      },
      borderRadius: {
        sm: "3px",
      },
      keyframes: {
        flashIn: {
          "0%": { backgroundColor: "#27272A" },
          "100%": { backgroundColor: "transparent" },
        },
      },
      animation: {
        flashIn: "flashIn 700ms ease-out",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
