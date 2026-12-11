import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "rgb(var(--bf-canvas-rgb) / <alpha-value>)",
        panel: "rgb(var(--bf-surface-rgb) / <alpha-value>)",
        hairline: "rgb(var(--bf-border-rgb) / <alpha-value>)",
        "hairline-hover": "rgb(var(--bf-hairline-hover-rgb) / <alpha-value>)",
        accent: "rgb(var(--bf-accent-rgb) / <alpha-value>)",
        violet: "rgb(var(--bf-violet-rgb) / <alpha-value>)",
        safe: "#10B981",
        alert: "#F43F5E",
        amber: "#F59E0B",
        muted: "rgb(var(--bf-muted-rgb) / <alpha-value>)",
        ink: "rgb(var(--bf-ink-rgb) / <alpha-value>)",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        bento: "24px",
      },
      boxShadow: {
        panel: "var(--bf-shadow)",
        glow: "0 0 32px rgb(var(--bf-accent-rgb) / 0.18)",
      },
      keyframes: {
        "border-beam": {
          "0%": { offsetDistance: "0%" },
          "100%": { offsetDistance: "100%" },
        },
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(10px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "200% 0" },
          "100%": { backgroundPosition: "-200% 0" },
        },
        "scan-x": {
          "0%": { transform: "translateX(-10%)", opacity: "0" },
          "40%": { opacity: "1" },
          "100%": { transform: "translateX(110%)", opacity: "0" },
        },
      },
      animation: {
        "border-beam": "border-beam calc(var(--duration)*1s) infinite linear",
        "fade-up": "fade-up 0.5s ease-out both",
        shimmer: "shimmer 8s linear infinite",
        "scan-x": "scan-x 7s ease-in-out infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;
