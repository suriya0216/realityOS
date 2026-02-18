/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#06070d",
        panel: "#0e1223",
        panel2: "#121832",
        accent: "#34d6b3",
        warning: "#f9a826",
        danger: "#ff5c7a",
        muted: "#9aa5ce",
      },
      fontFamily: {
        display: ["Space Grotesk", "sans-serif"],
        mono: ["IBM Plex Mono", "monospace"],
      },
      boxShadow: {
        glass: "0 12px 30px rgba(0,0,0,0.35)",
      },
      backgroundImage: {
        grid: "radial-gradient(circle at 1px 1px, rgba(120,130,180,0.25) 1px, transparent 0)",
      },
    },
  },
  plugins: [],
};

