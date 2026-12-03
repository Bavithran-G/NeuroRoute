/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 950: "#090812", 900: "#0D0B18", 850: "#110E1D", 800: "#131020", 750: "#19152A", 700: "#211B36", 600: "#29233B", 500: "#3A3352" },
        violet: { DEFAULT: "#8B5CF6", soft: "#A78BFA", deep: "#6D28D9", glow: "#7C3AED" },
        lav: { 50: "#F5F3FF", 200: "#DDD6FE", 300: "#C4B5FD" },
        mute: { DEFAULT: "#A6A1B5", dim: "#6F6984", faint: "#4A4560" },
        ok: "#34D399", warn: "#FBBF24", bad: "#F87171", info: "#67E8F9",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(139,92,246,.45), 0 0 24px -4px rgba(139,92,246,.55)",
        card: "0 1px 0 0 rgba(255,255,255,.03) inset, 0 8px 24px -12px rgba(0,0,0,.6)",
      },
      keyframes: {
        pulseRing: { "0%,100%": { boxShadow: "0 0 0 1px rgba(139,92,246,.6), 0 0 12px -2px rgba(139,92,246,.6)" }, "50%": { boxShadow: "0 0 0 1px rgba(167,139,250,.9), 0 0 28px 0 rgba(139,92,246,.75)" } },
        fadeUp: { from: { opacity: 0, transform: "translateY(6px)" }, to: { opacity: 1, transform: "none" } },
        shimmer: { "0%": { backgroundPosition: "-400px 0" }, "100%": { backgroundPosition: "400px 0" } },
      },
      animation: { pulseRing: "pulseRing 1.4s ease-in-out infinite", fadeUp: "fadeUp .35s ease-out both", shimmer: "shimmer 1.4s linear infinite" },
    },
  },
  plugins: [],
};
