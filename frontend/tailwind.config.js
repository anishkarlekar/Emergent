/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ["class"],
  content: ["./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Cormorant Garamond"', "serif"],
        sans: ['"Fraunces"', "Georgia", "serif"],
        body: ['"Inter"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "monospace"],
      },
      colors: {
        // Core palette per user brief
        base: "#FFFFFF",
        // Green family (buttons + primary boxes)
        green: {
          soft: "#D4EFD4",
          DEFAULT: "#B7E4B7",
          deep: "#6BA36B",
          border: "#8FCF8F",
        },
        pastel: {
          green: "#B8E4B8",
        },
        // Olive (inputs, titles)
        olive: {
          DEFAULT: "#6E7F32",
          light: "#8B9E3F",
          deep: "#4F5C22",
        },
        // Lavender panel (Schedules section)
        lavender: {
          DEFAULT: "#B39DDB",
          deep: "#9575CD",
          soft: "#D1C4E9",
        },
        // Magenta boxes inside Schedules
        magenta: {
          DEFAULT: "#E91E63",
          soft: "#F48FB1",
          deep: "#C2185B",
        },
        violet: {
          DEFAULT: "#7C3AED",
        },
        pink: {
          soft: "#FFD1DC",
        },
        ink: "#141414",
      },
      borderRadius: {
        pill: "9999px",
        card: "18px",
      },
      keyframes: {
        fadeUp: {
          "0%": { opacity: 0, transform: "translateY(12px)" },
          "100%": { opacity: 1, transform: "translateY(0)" },
        },
      },
      animation: {
        fadeUp: "fadeUp 600ms cubic-bezier(0.16,1,0.3,1) both",
      },
      backgroundImage: {
        handshake:
          "url('https://images.unsplash.com/photo-1521791136064-7986c2920216?auto=format&fit=crop&w=1920&q=80')",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
