import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type BfTheme = "carbon" | "porcelain";

const STORAGE_KEY = "bf-theme";

export function readStoredTheme(): BfTheme {
  if (typeof window === "undefined") return "carbon";
  return window.localStorage.getItem(STORAGE_KEY) === "porcelain" ? "porcelain" : "carbon";
}

/** Sync <html> class + data attributes so both CSS systems and canvas code agree. */
export function applyTheme(theme: BfTheme) {
  const root = document.documentElement;
  root.dataset.theme = theme === "carbon" ? "dark" : "light";
  root.dataset.mode = theme === "carbon" ? "dark" : "light";
  root.dataset.palette = theme;
  root.classList.remove("dark", "light");
  root.classList.add(theme === "carbon" ? "dark" : "light");
  root.style.colorScheme = theme === "carbon" ? "dark" : "light";
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", theme === "carbon" ? "#09090B" : "#F8FAFC");
}

type ThemeContextValue = {
  theme: BfTheme;
  setTheme: (theme: BfTheme) => void;
  toggleTheme: () => void;
};

const ThemeContext = createContext<ThemeContextValue>({
  theme: "carbon",
  setTheme: () => undefined,
  toggleTheme: () => undefined,
});

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<BfTheme>(readStoredTheme);

  useEffect(() => {
    applyTheme(theme);
    window.localStorage.setItem(STORAGE_KEY, theme);
  }, [theme]);

  const setTheme = useCallback((value: BfTheme) => setThemeState(value), []);
  const toggleTheme = useCallback(
    () => setThemeState((value) => (value === "carbon" ? "porcelain" : "carbon")),
    []
  );
  const value = useMemo(() => ({ theme, setTheme, toggleTheme }), [theme, setTheme, toggleTheme]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  return useContext(ThemeContext);
}
