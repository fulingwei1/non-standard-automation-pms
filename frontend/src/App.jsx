import { useState, useEffect, useMemo, useRef } from "react";
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import { App as AntdApp, ConfigProvider } from "antd";
import zhCN from "antd/locale/zh_CN";
import { Toaster } from "sonner";
import ErrorBoundary from "./components/ui/ErrorBoundary";
import { MainLayout } from "./components/layout/MainLayout";
import { AppRoutes } from "./routes/routeConfig";
import { PermissionProvider } from "./context/PermissionContext";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider, useTheme } from "./context/ThemeContext";
import { buildAntdTheme } from "./lib/antdTheme";

import Login from "./pages/Login";

function LoginRoute({ onLoginSuccess, isAuthenticated }) {
  useLocation();

  if (isAuthenticated) {
    return <Navigate to="/" replace />;
  }

  return <Login onLoginSuccess={onLoginSuccess} />;
}

function ThemedAppShell({ children }) {
  const { theme, isDark } = useTheme();
  const antdTheme = useMemo(() => buildAntdTheme(theme), [theme]);

  useEffect(() => {
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute("content", isDark ? "#0B1120" : "#F6F8FB");
    }
  }, [isDark]);

  return (
    <ConfigProvider theme={antdTheme} locale={zhCN}>
      <AntdApp>
        <Toaster
          position="top-right"
          richColors
          closeButton
          theme={isDark ? "dark" : "light"}
        />
        {children}
      </AntdApp>
    </ConfigProvider>
  );
}

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(
    !!localStorage.getItem("token"),
  );
  const lastTokenRef = useRef(localStorage.getItem("token"));

  useEffect(() => {
    const checkAuth = () => {
      const token = localStorage.getItem("token");
      if (token !== lastTokenRef.current) {
        lastTokenRef.current = token;
        setIsAuthenticated(!!token);
      }
    };

    checkAuth();
    window.addEventListener("storage", checkAuth);
    return () => {
      window.removeEventListener("storage", checkAuth);
    };
  }, []);

  const handleLogout = () => {
    localStorage.removeItem("token");
    localStorage.removeItem("user");
    lastTokenRef.current = null;
    setIsAuthenticated(false);
    window.location.href = "/login";
  };

  const handleLoginSuccess = () => {
    const token = localStorage.getItem("token");
    lastTokenRef.current = token;
    setIsAuthenticated(!!token);
  };

  return (
    <ErrorBoundary>
      <ThemeProvider>
        <ThemedAppShell>
          <Router>
            <Routes>
              <Route
                path="/login"
                element={
                  <LoginRoute
                    onLoginSuccess={handleLoginSuccess}
                    isAuthenticated={isAuthenticated}
                  />
                }
              />

              {!isAuthenticated ? (
                <Route path="*" element={<Navigate to="/login" replace />} />
              ) : (
                <Route
                  path="*"
                  element={
                    <AuthProvider>
                      <PermissionProvider>
                        <MainLayout onLogout={handleLogout}>
                          <ErrorBoundary>
                            <AppRoutes />
                          </ErrorBoundary>
                        </MainLayout>
                      </PermissionProvider>
                    </AuthProvider>
                  }
                />
              )}
            </Routes>
          </Router>
        </ThemedAppShell>
      </ThemeProvider>
    </ErrorBoundary>
  );
}

export default App;
