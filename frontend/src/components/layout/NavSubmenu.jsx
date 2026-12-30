/**
 * 侧栏二级折叠子菜单
 */
import { memo, useState } from "react";
import { useLocation } from "react-router-dom";
import { ChevronDown } from "lucide-react";
import { cn } from "../../lib/utils";
import { Box } from "lucide-react";
import { resolveIcon } from "@/utils/iconMap";
import NavItem from "./NavItem";

function itemHasPermission(item, checkPermission) {
  if (item.permissionAll?.some((code) => !checkPermission?.(code))) {
    return false;
  }
  if (!item.permission && !item.permissionAny) {
    return true;
  }
  if (!checkPermission) {
    return true;
  }
  if (Array.isArray(item.permissionAny) && item.permissionAny.length > 0) {
    return item.permissionAny.some((code) =>
      Array.isArray(code)
        ? code.length > 0 && code.every((part) => checkPermission(part))
        : checkPermission(code),
    );
  }
  if (item.permission) {
    return checkPermission(item.permission);
  }
  return true;
}

function isChildActive(children, pathname) {
  return (children || []).some(
    (child) =>
      pathname === child.path ||
      (child.path && pathname.startsWith(`${child.path.split("?")[0]}`)),
  );
}

const NavSubmenu = memo(function NavSubmenu({
  item,
  iconMap,
  collapsed = false,
  favorites = [],
  onToggleFavorite,
  activePath,
  checkPermission,
}) {
  const location = useLocation();
  const children = item.children || [];
  const childActive = isChildActive(children, location.pathname);
  const [open, setOpen] = useState(childActive);
  const iconCandidate =
    item?.icon && typeof item.icon === "string"
      ? iconMap[item.icon] || item.icon
      : item?.icon;
  const Icon = resolveIcon(iconCandidate, Box);

  if (collapsed) {
    return (
      <div className="space-y-1">
        {children.map((child) => {
          const hasPermission = itemHasPermission(child, checkPermission);
          const isFavorite = (favorites || []).some((fav) => fav.path === child.path);
          return (
            <NavItem
              key={child.path}
              item={child}
              iconMap={iconMap}
              collapsed={collapsed}
              isFavorite={isFavorite}
              onToggleFavorite={onToggleFavorite}
              activePath={activePath}
              disabled={!hasPermission}
              disabledReason={child.permissionLabel || child.permission}
            />
          );
        })}
      </div>
    );
  }

  return (
    <div className="space-y-1">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className={cn(
          "group relative flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-all",
          childActive
            ? "bg-primary/10 text-primary"
            : "text-muted-foreground hover:bg-surface-200/80 dark:hover:bg-white/[0.04] hover:text-foreground",
        )}
      >
        <Icon className="h-5 w-5 flex-shrink-0 text-muted-foreground" />
        <span className="flex-1 truncate text-left" title={item.name}>
          {item.name}
        </span>
        <ChevronDown
          className={cn(
            "h-4 w-4 text-muted-foreground transition-transform",
            open && "rotate-180",
          )}
        />
      </button>
      {open ? (
        <div className="ml-3 space-y-1 border-l border-border pl-2">
          {children.map((child) => {
            const hasPermission = itemHasPermission(child, checkPermission);
            const isFavorite = (favorites || []).some(
              (fav) => fav.path === child.path,
            );
            return (
              <NavItem
                key={child.path}
                item={child}
                iconMap={iconMap}
                collapsed={false}
                isFavorite={isFavorite}
                onToggleFavorite={onToggleFavorite}
                activePath={activePath}
                disabled={!hasPermission}
                disabledReason={child.permissionLabel || child.permission}
              />
            );
          })}
        </div>
      ) : null}
    </div>
  );
});

NavSubmenu.displayName = "NavSubmenu";

export default NavSubmenu;
export { itemHasPermission };
