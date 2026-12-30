import { Moon, Sun } from "lucide-react";
import { cn } from "../../lib/utils";
import { useTheme, THEME_DARK } from "../../context/ThemeContext";

/**
 * 顶栏浅色 / 深色一键切换
 */
export function ThemeToggle({ className }) {
  const { theme, toggleTheme, isDark } = useTheme();

  return (
    <button
      type="button"
      aria-label={isDark ? "切换到浅色模式" : "切换到深色模式"}
      title={isDark ? "浅色模式" : "深色模式"}
      onClick={toggleTheme}
      data-testid="theme-toggle"
      data-theme={theme}
      className={cn(
        "relative p-2.5 rounded-xl",
        "text-muted-foreground hover:text-foreground",
        "hover:bg-surface-200/80 dark:hover:bg-white/[0.06]",
        "transition-colors duration-200",
        className,
      )}
    >
      {theme === THEME_DARK ? (
        <Sun className="h-5 w-5" />
      ) : (
        <Moon className="h-5 w-5" />
      )}
    </button>
  );
}

export default ThemeToggle;
