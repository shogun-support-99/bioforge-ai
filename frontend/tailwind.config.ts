import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "rgb(var(--bf-canvas-rgb) / <alpha-value>)",
        panel: "rgb(var(--bf-surface-rgb) / <alpha-value>)",
        elevated: "rgb(var(--bf-elevated-rgb) / <alpha-value>)",
        hairline: "rgb(var(--bf-border-rgb) / <alpha-value>)",
        "hairline-hover": "rgb(var(--bf-hairline-hover-rgb) / <alpha-value>)",
        accent: "rgb(var(--bf-accent-rgb) / <alpha-value>)",
        violet: "rgb(var(--bf-violet-rgb) / <alpha-value>)",
        safe: "#10B981",
        alert: "#E11D48",
        amber: "#D97706",
        muted: "rgb(var(--bf-muted-rgb) / <alpha-value>)",
        ink: "rgb(var(--bf-ink-rgb) / <alpha-value>)",
      },
      fontFamily: {
        sans: ["Plus Jakarta Sans", "ui-sans-serif", "system-ui", "sans-serif"],
        serif: ["Instrument Serif", "ui-serif", "Georgia", "serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        bento: "12px",
      },
      boxShadow: {
        panel: "var(--bf-shadow)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.45s ease-out both",
      },
    },
  },
  plugins: [],
} satisfies Config;
