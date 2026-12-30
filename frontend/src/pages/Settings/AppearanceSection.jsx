import { Sun, Moon, Check } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "../../components/ui/card";
import { cn } from "../../lib/utils";
import {
  useTheme,
  THEME_LIGHT,
  THEME_DARK,
} from "../../context/ThemeContext";

const themes = [
  { id: THEME_LIGHT, label: "浅色", icon: Sun, hint: "企业级浅色专业风（默认）" },
  { id: THEME_DARK, label: "深色", icon: Moon, hint: "深色科技风" },
];

export default function AppearanceSection() {
  const { theme, setTheme } = useTheme();

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>主题模式</CardTitle>
          <CardDescription>
            默认浅色专业风；可随时切换深色科技风，设置会持久化到本机。
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-4">
            {themes.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTheme(t.id)}
                className={cn(
                  "p-4 rounded-xl border-2 transition-all text-left",
                  theme === t.id
                    ? "border-primary bg-primary/10"
                    : "border-border bg-card-muted hover:border-primary/40",
                )}
              >
                <t.icon
                  className={cn(
                    "w-8 h-8 mb-2",
                    theme === t.id ? "text-primary" : "text-muted-foreground",
                  )}
                />
                <div
                  className={cn(
                    "text-sm font-medium",
                    theme === t.id ? "text-primary" : "text-foreground",
                  )}
                >
                  {t.label}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{t.hint}</p>
                {theme === t.id && (
                  <div className="mt-2">
                    <Check className="w-4 h-4 text-primary" />
                  </div>
                )}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
