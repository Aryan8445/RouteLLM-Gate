/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F7F7F5",
        surface: "#FFFFFF",
        ink: "#19191B",
        muted: "#4A4A52",
        rule: "#DFDFDA",
        ruleStrong: "#C4C4BC",
        cobalt: "#1D4ED8",
        cobaltHover: "#1E40AF",
        ok: "#15803D",
        warn: "#B45309",
        bad: "#B91C1C",
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};
