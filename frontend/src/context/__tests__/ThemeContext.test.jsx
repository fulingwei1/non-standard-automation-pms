import { describe, it, expect, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";
import {
  ThemeProvider,
  useTheme,
  THEME_STORAGE_KEY,
  THEME_LIGHT,
  THEME_DARK,
  applyThemeClass,
  readStoredTheme,
} from "../ThemeContext";

function Probe() {
  const { theme, isDark, toggleTheme, setTheme } = useTheme();
  return (
    <div>
      <span data-testid="theme">{theme}</span>
      <span data-testid="is-dark">{String(isDark)}</span>
      <button type="button" onClick={toggleTheme}>
        toggle
      </button>
      <button type="button" onClick={() => setTheme(THEME_DARK)}>
        dark
      </button>
      <button type="button" onClick={() => setTheme(THEME_LIGHT)}>
        light
      </button>
    </div>
  );
}

describe("ThemeContext", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove("dark");
    delete document.documentElement.dataset.theme;
  });

  afterEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove("dark");
  });

  it("defaults to light and persists toggle to dark", () => {
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    );

    expect(screen.getByTestId("theme").textContent).toBe(THEME_LIGHT);
    expect(document.documentElement.classList.contains("dark")).toBe(false);

    fireEvent.click(screen.getByText("toggle"));

    expect(screen.getByTestId("theme").textContent).toBe(THEME_DARK);
    expect(screen.getByTestId("is-dark").textContent).toBe("true");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe(THEME_DARK);
  });

  it("reads stored dark theme on mount", () => {
    localStorage.setItem(THEME_STORAGE_KEY, THEME_DARK);
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    );
    expect(screen.getByTestId("theme").textContent).toBe(THEME_DARK);
    expect(document.documentElement.dataset.theme).toBe(THEME_DARK);
  });

  it("applyThemeClass and readStoredTheme helpers work", () => {
    expect(readStoredTheme()).toBe(THEME_LIGHT);
    act(() => {
      applyThemeClass(THEME_DARK);
    });
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    localStorage.setItem(THEME_STORAGE_KEY, THEME_DARK);
    expect(readStoredTheme()).toBe(THEME_DARK);
  });
});
