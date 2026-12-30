import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

export const THEME_STORAGE_KEY = "pms-theme";
export const THEME_LIGHT = "light";
export const THEME_DARK = "dark";

/**
 * 在 React 挂载前也可调用：同步 html class / data-theme，避免主题闪烁。
 */
export function applyThemeClass(theme) {
  if (typeof document === "undefined") return theme;
  const root = document.documentElement;
  const next = theme === THEME_DARK ? THEME_DARK : THEME_LIGHT;
  root.classList.toggle("dark", next === THEME_DARK);
  root.dataset.theme = next;
  root.style.colorScheme = next;
  return next;
}

export function readStoredTheme() {
  if (typeof window === "undefined") return THEME_LIGHT;
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (stored === THEME_DARK || stored === THEME_LIGHT) return stored;
  } catch {
    // ignore storage failures
  }
  return THEME_LIGHT;
}

const ThemeContext = createContext({
  theme: THEME_LIGHT,
  isDark: false,
  setTheme: () => {},
  toggleTheme: () => {},
});

export function ThemeProvider({ children, defaultTheme = THEME_LIGHT }) {
  const [theme, setThemeState] = useState(() => {
    const initial = readStoredTheme() || defaultTheme;
    applyThemeClass(initial);
    return initial;
  });

  useEffect(() => {
    applyThemeClass(theme);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // ignore storage failures
    }
  }, [theme]);

  const setTheme = useCallback((next) => {
    setThemeState(next === THEME_DARK ? THEME_DARK : THEME_LIGHT);
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) =>
      prev === THEME_DARK ? THEME_LIGHT : THEME_DARK,
    );
  }, []);

  const value = useMemo(
    () => ({
      theme,
      isDark: theme === THEME_DARK,
      setTheme,
      toggleTheme,
    }),
    [theme, setTheme, toggleTheme],
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}

export default ThemeContext;
