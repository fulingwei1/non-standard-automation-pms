import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { cn } from "../../lib/utils";
import {
  Search,
  Bell,
  ChevronDown,
  Settings,
  User,
  LogOut,
  Command,
} from "lucide-react";
import { Avatar, AvatarFallback, AvatarImage } from "../ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "../ui/dropdown-menu";
import { getRoleInfo } from "../../lib/roleConfig";
import { notificationApi } from "../../services/api";
import { useDeployMode } from "../../hooks/useDeployMode";
import { ThemeToggle } from "./ThemeToggle";

const extractUnreadCount = (response) =>
  Number(
    response?.data?.data?.unread_count ??
      response?.data?.unread_count ??
      response?.data?.count ??
      response?.unread_count ??
      response?.count ??
      0,
  );

export function Header({ sidebarCollapsed = false, user, onLogout }) {
  const navigate = useNavigate();
  const { isIpoStandalone } = useDeployMode();
  const [unreadCount, setUnreadCount] = useState(0);

  const currentUser = useMemo(() => {
    try {
      if (user) {
        return user;
      }
      const userStr = localStorage.getItem("user");
      if (userStr) {
        return JSON.parse(userStr);
      }
      return null;
    } catch (e) {
      console.warn("Failed to parse user from localStorage:", e);
      return null;
    }
  }, [user]);

  const welcomeMessage = useMemo(() => {
    const hour = new Date().getHours();
    if (hour < 6) {
      return "夜深了，注意休息";
    }
    if (hour < 9) {
      return "早上好";
    }
    if (hour < 12) {
      return "上午好";
    }
    if (hour < 14) {
      return "中午好";
    }
    if (hour < 18) {
      return "下午好";
    }
    if (hour < 22) {
      return "晚上好";
    }
    return "夜深了，注意休息";
  }, []);

  const roleInfo = useMemo(() => {
    if (!currentUser) {
      return null;
    }
    const hasUser =
      currentUser?.id ||
      currentUser?.username ||
      currentUser?.real_name ||
      currentUser?.name;
    if (!hasUser) {
      return getRoleInfo("unknown");
    }
    const role =
      currentUser.role ||
      currentUser.role_code ||
      currentUser.role_name ||
      (Array.isArray(currentUser.roles) && currentUser.roles?.length > 0
        ? currentUser.roles[0]
        : "unknown");
    return getRoleInfo(role);
  }, [currentUser]);

  const displayName =
    currentUser?.real_name ||
    currentUser?.name ||
    currentUser?.username ||
    "用户";
  const displayUsername = currentUser?.username || "";
  const displayRole = roleInfo?.name || "";
  const unreadBadge = unreadCount > 99 ? "99+" : String(unreadCount);
  const searchPlaceholder = isIpoStandalone
    ? "搜索报告期、底稿、科目或红灯..."
    : "搜索项目、设备...";

  useEffect(() => {
    let active = true;

    const refreshUnreadCount = () => {
      notificationApi
        .getUnreadCount()
        .then((response) => {
          if (active) {
            setUnreadCount(extractUnreadCount(response));
          }
        })
        .catch(() => {
          if (active) {
            setUnreadCount(0);
          }
        });
    };

    refreshUnreadCount();
    const interval = setInterval(refreshUnreadCount, 30000);
    window.addEventListener("notifications:updated", refreshUnreadCount);

    return () => {
      active = false;
      clearInterval(interval);
      window.removeEventListener("notifications:updated", refreshUnreadCount);
    };
  }, []);

  return (
    <header
      className={cn(
        "fixed top-0 right-0 z-30",
        "h-[52px] flex items-center justify-between px-4",
        "bg-[var(--header)]",
        "border-b border-border",
        "transition-all duration-300",
        sidebarCollapsed ? "left-[72px]" : "left-[232px]",
      )}
    >
      <div className="flex items-center gap-3 flex-1 min-w-0">
        <div className="hidden md:block text-[13px] text-muted-foreground truncate">
          <span className="text-foreground font-medium">{welcomeMessage}</span>
          {displayName && displayName !== "用户" && (
            <span className="ml-1.5">，{displayName}</span>
          )}
        </div>

        <button
          type="button"
          onClick={() => {}}
          className={cn(
            "flex items-center gap-2 h-8 px-3 rounded-md",
            "bg-surface-200 border border-transparent",
            "text-[13px] text-muted-foreground",
            "hover:bg-surface-300/80",
            "transition-colors duration-150",
            "hidden md:flex md:min-w-[240px] md:max-w-[360px]",
          )}
        >
          <Search className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate">{searchPlaceholder}</span>
          <div className="ml-auto flex items-center gap-0.5 text-[11px] text-muted-foreground">
            <Command className="h-3 w-3" />
            <span>K</span>
          </div>
        </button>
      </div>

      <div className="flex items-center gap-1">
        <ThemeToggle />

        <button
          type="button"
          aria-label="通知中心"
          onClick={() => navigate("/notifications")}
          className={cn(
            "relative p-1.5 rounded-md",
            "text-muted-foreground hover:text-foreground",
            "hover:bg-surface-200",
            "transition-colors duration-150",
          )}
        >
          <Bell className="h-4 w-4" />
          {unreadCount > 0 && (
            <span className="absolute -top-0.5 -right-0.5 min-w-4 h-4 px-1 rounded-[4px] bg-[var(--status-danger-fg)] text-[10px] font-semibold leading-4 text-white text-center">
              {unreadBadge}
            </span>
          )}
        </button>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className={cn(
                "flex items-center gap-2 pl-2 pr-1.5 py-1 rounded-md",
                "hover:bg-surface-200",
                "transition-colors duration-150",
              )}
            >
              <Avatar className="h-7 w-7">
                {currentUser?.avatar && (
                  <AvatarImage src={currentUser.avatar} />
                )}
                <AvatarFallback className="bg-primary text-primary-foreground text-xs">
                  {displayName[0]?.toUpperCase() || "用"}
                </AvatarFallback>
              </Avatar>
              <div className="text-left hidden sm:block">
                <p className="text-[13px] font-medium text-foreground leading-tight">
                  {displayName}
                </p>
                <p className="text-[11px] text-muted-foreground leading-tight">
                  {displayUsername || displayRole || "用户"}
                </p>
              </div>
              <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuItem>
              <User className="h-4 w-4 mr-2" />
              个人信息
            </DropdownMenuItem>
            <DropdownMenuItem>
              <Settings className="h-4 w-4 mr-2" />
              账户设置
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem className="text-red-500" onClick={onLogout}>
              <LogOut className="h-4 w-4 mr-2" />
              退出登录
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}

export default Header;
