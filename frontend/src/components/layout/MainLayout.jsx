import { useState, useEffect } from "react";
import { cn } from "../../lib/utils";
import { Sidebar } from "./Sidebar";
import { Header } from "./Header";
import { ToastContainer, useToast } from "../ui";
import { AnimatedPage } from "../common/AnimatedPage";
import CommandBar from "../ai/CommandBar";
import IpoStandaloneRouteGuard from "./IpoStandaloneRouteGuard";
import { useDeployMode } from "../../hooks/useDeployMode";

/**
 * 主布局组件
 */
export function MainLayout({ children, onLogout }) {
  const { brandName, isIpoStandalone } = useDeployMode();

  useEffect(() => {
    if (isIpoStandalone && brandName) {
      document.title = brandName;
    }
  }, [brandName, isIpoStandalone]);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => window.matchMedia?.("(max-width: 767px)")?.matches ?? false,
  );
  useEffect(() => {
    const screen = window.matchMedia?.("(max-width: 767px)");
    const adjustSidebar = (event) => setSidebarCollapsed(event.matches);
    screen?.addEventListener?.("change", adjustSidebar);
    return () => screen?.removeEventListener?.("change", adjustSidebar);
  }, []);
  const { toasts, removeToast } = useToast();
  // Get user from localStorage
  const [user, setUser] = useState(() => {
    try {
      const userStr = localStorage.getItem("user");
      if (userStr) {
        return JSON.parse(userStr);
      }
    } catch (e) {
      console.warn("Failed to parse user from localStorage:", e);
    }
    return null;
  });

  // Update user when localStorage changes
  useEffect(() => {
    const handleStorageChange = () => {
      try {
        const userStr = localStorage.getItem("user");
        if (userStr) {
          setUser(JSON.parse(userStr));
        } else {
          setUser(null);
        }
      } catch (e) {
        console.warn("Failed to parse user from localStorage:", e);
        setUser(null);
      }
    };

    // Listen for storage events (from other tabs)
    window.addEventListener("storage", handleStorageChange);

    // Also check on mount
    handleStorageChange();

    return () => {
      window.removeEventListener("storage", handleStorageChange);
    };
  }, []);

  return (
    <div className="min-h-screen bg-surface-0">
      <ToastContainer toasts={toasts} onClose={removeToast} />
      {/* 全局 AI 命令栏 Cmd/Ctrl+K */}
      <CommandBar />
      {/* Sidebar */}
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggle={() => setSidebarCollapsed(!sidebarCollapsed)}
        onLogout={onLogout}
      />

      {/* Header */}
      <Header
        sidebarCollapsed={sidebarCollapsed}
        user={user}
        onLogout={onLogout}
      />

      {/* Main Content */}
      <main
        className={cn(
          "pt-[52px] min-h-screen transition-all duration-300",
          sidebarCollapsed ? "pl-[72px]" : "pl-[232px]",
        )}
      >
        <div className="p-3 md:p-4">
          <IpoStandaloneRouteGuard>
            <AnimatedPage>{children}</AnimatedPage>
          </IpoStandaloneRouteGuard>
        </div>
      </main>
    </div>
  );
}
