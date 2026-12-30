/**
 * NavItem - 导航项组件（优化性能）
 * 使用 memo 避免不必要的重渲染
 * 支持权限控制：无权限时显示置灰状态和提示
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
      {isActive && (
        <motion.div
          layoutId="activeNav"
          className="absolute left-0 top-1/2 -translate-y-1/2 w-1 h-5 rounded-full bg-primary"
          transition={{ type: "spring", duration: 0.5 }}
        />
      )}

      <Icon
        className={cn(
          "h-5 w-5 flex-shrink-0",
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
              "min-w-0 flex-1 leading-snug break-words whitespace-normal",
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
        <span className="ml-auto shrink-0 px-2 py-0.5 text-xs rounded-full bg-red-500/15 text-red-600 dark:text-red-400">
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
            "p-1 rounded hover:bg-surface-200 dark:hover:bg-white/10 ml-auto shrink-0",
          )}
          title={isFavorite ? "取消收藏" : "收藏"}
        >
          <Star
            className={cn(
              "h-4 w-4",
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
            "absolute left-full ml-2 px-3 py-1.5 rounded-lg",
            "bg-card border border-border text-sm whitespace-nowrap shadow-md",
            "opacity-0 invisible group-hover:opacity-100 group-hover:visible",
            "transition-all duration-200 z-50",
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
            "absolute left-full ml-2 px-3 py-1.5 rounded-lg",
            "bg-card border border-border text-sm whitespace-nowrap text-muted-foreground shadow-md",
            "opacity-0 invisible group-hover:opacity-100 group-hover:visible",
            "transition-all duration-200 z-50",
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
            "relative flex items-start gap-3 px-3 py-2.5 rounded-xl",
            "text-sm font-medium transition-all duration-200",
            "text-muted-foreground/60 cursor-not-allowed",
            collapsed && "justify-center items-center",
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
          "relative flex items-start gap-3 px-3 py-2.5 rounded-xl",
          "text-sm font-medium transition-all duration-200",
          isActive
            ? "text-primary bg-primary/10 dark:bg-primary/15"
            : "text-muted-foreground hover:text-foreground hover:bg-surface-200/80 dark:hover:bg-white/[0.04]",
          collapsed && "justify-center items-center",
        )}
      >
        {content}
      </Link>
    </div>
  );
});

NavItem.displayName = "NavItem";

export default NavItem;
