/**
 * NavItem - 导航项组件（飞书风格：36px 高、圆角 6px、柔和选中底）
 */
import { memo } from "react";
import { Link, useLocation } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { cn } from "../../lib/utils";
import { Star, Lock } from "lucide-react";
import { Box } from "lucide-react";
import { resolveIcon } from "@/utils/iconMap";

const NavItem = memo(function NavItem({
  item,
  iconMap,
  collapsed = false,
  isFavorite = false,
  onToggleFavorite,
  activePath,
  disabled = false,
  disabledReason = "",
}) {
  const location = useLocation();
  const isActive =
    !disabled &&
    (location.pathname === item.path || activePath === item.path);
  const iconCandidate =
    item?.icon && typeof item.icon === "string"
      ? iconMap[item.icon] || item.icon
      : item?.icon;
  const Icon = resolveIcon(iconCandidate, Box);

  const content = (
    <>
      <Icon
        className={cn(
          "h-4 w-4 flex-shrink-0",
          disabled
            ? "text-muted-foreground/50"
            : isActive
              ? "text-primary"
              : "text-muted-foreground group-hover:text-foreground",
        )}
      />

      <AnimatePresence>
        {!collapsed && (
          <motion.span
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            title={item.name}
            className={cn(
              "min-w-0 flex-1 leading-none truncate text-[13px]",
              disabled && "text-muted-foreground/60",
            )}
          >
            {item.name}
          </motion.span>
        )}
      </AnimatePresence>

      {disabled && !collapsed && (
        <Lock className="h-3.5 w-3.5 text-muted-foreground/60 ml-auto shrink-0" />
      )}

      {item.badge && !collapsed && !disabled && (
        <span className="ml-auto shrink-0 px-1.5 py-0.5 text-[11px] rounded-[4px] bg-[var(--status-danger-bg)] text-[var(--status-danger-fg)]">
          {item.badge}
        </span>
      )}

      {!collapsed && !item.badge && !disabled && onToggleFavorite && (
        <button
          type="button"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            onToggleFavorite(item.path, item.name, item.icon);
          }}
          className={cn(
            "opacity-0 group-hover:opacity-100 transition-opacity",
            "p-0.5 rounded hover:bg-surface-200 dark:hover:bg-white/10 ml-auto shrink-0",
          )}
          title={isFavorite ? "取消收藏" : "收藏"}
        >
          <Star
            className={cn(
              "h-3.5 w-3.5",
              isFavorite
                ? "text-amber-500 fill-amber-500"
                : "text-muted-foreground hover:text-amber-500",
            )}
          />
        </button>
      )}

      {collapsed && (
        <div
          className={cn(
            "absolute left-full ml-2 px-2.5 py-1.5 rounded-md",
            "bg-card border border-border text-[13px] whitespace-nowrap",
            "opacity-0 invisible group-hover:opacity-100 group-hover:visible",
            "transition-all duration-150 z-50",
            disabled ? "text-muted-foreground" : "text-foreground",
          )}
        >
          {item.name}
          {disabled && disabledReason && (
            <div className="text-xs text-muted-foreground mt-0.5">
              需要「{disabledReason}」权限
            </div>
          )}
        </div>
      )}

      {!collapsed && disabled && disabledReason && (
        <div
          className={cn(
            "absolute left-full ml-2 px-2.5 py-1.5 rounded-md",
            "bg-card border border-border text-[13px] whitespace-nowrap text-muted-foreground",
            "opacity-0 invisible group-hover:opacity-100 group-hover:visible",
            "transition-all duration-150 z-50",
          )}
        >
          需要「{disabledReason}」权限
        </div>
      )}
    </>
  );

  if (disabled) {
    return (
      <div className="relative group">
        <div
          className={cn(
            "relative flex items-center gap-2 h-9 px-2.5 rounded-md",
            "text-[13px] font-medium transition-colors duration-150",
            "text-muted-foreground/60 cursor-not-allowed",
            collapsed && "justify-center",
          )}
        >
          {content}
        </div>
      </div>
    );
  }

  return (
    <div className="relative group">
      <Link
        to={item.path}
        title={item.name}
        className={cn(
          "relative flex items-center gap-2 h-9 px-2.5 rounded-md",
          "text-[13px] font-medium transition-colors duration-150",
          isActive
            ? "text-primary bg-[var(--primary-soft)]"
            : "text-muted-foreground hover:text-foreground hover:bg-surface-200",
          collapsed && "justify-center",
        )}
      >
        {content}
      </Link>
    </div>
  );
});

NavItem.displayName = "NavItem";

export default NavItem;
