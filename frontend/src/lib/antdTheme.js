import { theme } from "antd";

const FONT_FAMILY =
  "'Inter var', 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";

/** 企业深蓝主色（浅色专业风 / 深色科技风共用） */
export const ANTD_PRIMARY = "#1D4ED8";

export function buildAntdTheme(mode = "light") {
  const isDark = mode === "dark";

  return {
    algorithm: isDark ? theme.darkAlgorithm : theme.defaultAlgorithm,
    token: {
      colorPrimary: ANTD_PRIMARY,
      colorLink: ANTD_PRIMARY,
      colorLinkHover: isDark ? "#60A5FA" : "#1E40AF",
      colorBgContainer: isDark ? "#111827" : "#FFFFFF",
      colorBgElevated: isDark ? "#161F30" : "#FFFFFF",
      colorBgLayout: isDark ? "#0B1120" : "#F6F8FB",
      colorBgSpotlight: isDark ? "#1F2937" : "#F1F5F9",
      colorBorder: isDark ? "#273549" : "#E2E8F0",
      colorBorderSecondary: isDark ? "#1F2937" : "#E5EAF2",
      colorText: isDark ? "#F8FAFC" : "#0F172A",
      colorTextSecondary: isDark ? "#94A3B8" : "#475569",
      colorTextTertiary: isDark ? "#94A3B8" : "#64748B",
      colorTextQuaternary: isDark ? "#64748B" : "#94A3B8",
      borderRadius: 8,
      borderRadiusLG: 12,
      borderRadiusSM: 6,
      fontFamily: FONT_FAMILY,
    },
    components: {
      Card: {
        colorBgContainer: isDark ? "#111827" : "#FFFFFF",
        colorBorderSecondary: isDark ? "#273549" : "#E2E8F0",
      },
      Table: {
        colorBgContainer: isDark ? "#111827" : "#FFFFFF",
        headerBg: isDark ? "#161F30" : "#F8FAFC",
        rowHoverBg: isDark ? "#1A2333" : "#F1F5F9",
        borderColor: isDark ? "#273549" : "#E2E8F0",
      },
      Input: {
        colorBgContainer: isDark ? "#161F30" : "#FFFFFF",
        colorBorder: isDark ? "#273549" : "#E2E8F0",
      },
      Select: {
        colorBgContainer: isDark ? "#161F30" : "#FFFFFF",
        colorBgElevated: isDark ? "#161F30" : "#FFFFFF",
        optionSelectedBg: isDark ? "#1F2937" : "#EFF6FF",
      },
      Modal: {
        contentBg: isDark ? "#111827" : "#FFFFFF",
        headerBg: isDark ? "#111827" : "#FFFFFF",
      },
      Tabs: {
        colorBgContainer: "transparent",
        itemSelectedColor: ANTD_PRIMARY,
        inkBarColor: ANTD_PRIMARY,
      },
      Button: {
        colorBgContainer: isDark ? "#161F30" : "#FFFFFF",
        defaultBorderColor: isDark ? "#273549" : "#E2E8F0",
      },
      Tag: {
        colorBgContainer: isDark ? "#161F30" : "#F1F5F9",
      },
      Statistic: {
        colorTextDescription: isDark ? "#94A3B8" : "#64748B",
      },
      Progress: {
        defaultColor: ANTD_PRIMARY,
      },
    },
  };
}
