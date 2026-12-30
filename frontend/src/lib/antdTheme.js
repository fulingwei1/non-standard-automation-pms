import { theme } from "antd";

const FONT_FAMILY =
  "'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif";

/** 飞书主蓝 */
export const ANTD_PRIMARY = "#3370FF";

export function buildAntdTheme(mode = "light") {
  const isDark = mode === "dark";

  return {
    algorithm: isDark ? theme.darkAlgorithm : theme.defaultAlgorithm,
    token: {
      colorPrimary: ANTD_PRIMARY,
      colorPrimaryHover: isDark ? "#6B9AFF" : "#245BDB",
      colorPrimaryActive: isDark ? "#3370FF" : "#1B4AC4",
      colorLink: ANTD_PRIMARY,
      colorLinkHover: isDark ? "#6B9AFF" : "#245BDB",
      colorBgContainer: isDark ? "#1F2329" : "#FFFFFF",
      colorBgElevated: isDark ? "#2B3038" : "#FFFFFF",
      colorBgLayout: isDark ? "#14161A" : "#F5F6F7",
      colorBgSpotlight: isDark ? "#2B3038" : "#F2F3F5",
      colorBorder: isDark ? "#373C43" : "#DEE0E3",
      colorBorderSecondary: isDark ? "#2B3038" : "#DEE0E3",
      colorText: isDark ? "#F2F3F5" : "#1F2329",
      colorTextSecondary: isDark ? "#A6AAB0" : "#646A73",
      colorTextTertiary: isDark ? "#8F959E" : "#8F959E",
      colorTextQuaternary: isDark ? "#8F959E" : "#8F959E",
      borderRadius: 6,
      borderRadiusLG: 8,
      borderRadiusSM: 4,
      controlHeight: 32,
      controlHeightLG: 36,
      controlHeightSM: 28,
      fontFamily: FONT_FAMILY,
      fontSize: 14,
      boxShadow: "0 1px 2px rgba(31, 35, 41, 0.04)",
      boxShadowSecondary: "0 1px 2px rgba(31, 35, 41, 0.04)",
    },
    components: {
      Card: {
        colorBgContainer: isDark ? "#1F2329" : "#FFFFFF",
        colorBorderSecondary: isDark ? "#373C43" : "#DEE0E3",
        borderRadiusLG: 8,
        paddingLG: 16,
      },
      Table: {
        colorBgContainer: isDark ? "#1F2329" : "#FFFFFF",
        headerBg: isDark ? "#2B3038" : "#F5F6F7",
        headerColor: isDark ? "#A6AAB0" : "#646A73",
        rowHoverBg: isDark ? "#2B3038" : "#F5F6F7",
        borderColor: isDark ? "#373C43" : "#DEE0E3",
        cellPaddingBlock: 10,
        cellPaddingInline: 12,
        headerBorderRadius: 0,
      },
      Input: {
        colorBgContainer: isDark ? "#2B3038" : "#FFFFFF",
        colorBorder: isDark ? "#373C43" : "#DEE0E3",
        borderRadius: 6,
        controlHeight: 32,
      },
      Select: {
        colorBgContainer: isDark ? "#2B3038" : "#FFFFFF",
        colorBgElevated: isDark ? "#2B3038" : "#FFFFFF",
        optionSelectedBg: isDark ? "rgba(51, 112, 255, 0.15)" : "#E8F0FF",
        borderRadius: 6,
        controlHeight: 32,
      },
      Modal: {
        contentBg: isDark ? "#1F2329" : "#FFFFFF",
        headerBg: isDark ? "#1F2329" : "#FFFFFF",
        borderRadiusLG: 8,
      },
      Tabs: {
        colorBgContainer: "transparent",
        itemSelectedColor: isDark ? "#4E83FD" : ANTD_PRIMARY,
        inkBarColor: isDark ? "#4E83FD" : ANTD_PRIMARY,
        itemColor: isDark ? "#A6AAB0" : "#646A73",
        itemHoverColor: isDark ? "#F2F3F5" : "#1F2329",
        horizontalItemPadding: "10px 12px",
        titleFontSize: 14,
      },
      Button: {
        colorBgContainer: isDark ? "#2B3038" : "#FFFFFF",
        defaultBorderColor: isDark ? "#373C43" : "#DEE0E3",
        borderRadius: 6,
        controlHeight: 32,
        primaryShadow: "none",
        defaultShadow: "none",
      },
      Tag: {
        borderRadiusSM: 4,
        defaultBg: isDark ? "#2B3038" : "#F2F3F5",
      },
      Statistic: {
        colorTextDescription: isDark ? "#A6AAB0" : "#646A73",
      },
      Progress: {
        defaultColor: ANTD_PRIMARY,
      },
    },
  };
}
