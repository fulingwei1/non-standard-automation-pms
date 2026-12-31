import forms from '@tailwindcss/forms'
import typography from '@tailwindcss/typography'
import tailwindcssAnimate from 'tailwindcss-animate'

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      // 飞书配色系统
      colors: {
        // 主色调 - 飞书蓝
        primary: {
          50: '#e8f0ff',
          100: '#d6e4ff',
          200: '#b3ccff',
          300: '#8fb3ff',
          400: '#6b9aff',
          500: '#4e83fd',
          600: '#3370ff',
          700: '#245bdb',
          800: '#1b4ac4',
          900: '#143799',
          950: '#0f2a73',
          DEFAULT: '#3370ff',
        },
        // 语义表面（实际色值由 CSS 变量按浅/深主题切换）
        surface: {
          0: 'var(--surface-0)',
          50: 'var(--surface-50)',
          100: 'var(--surface-100)',
          200: 'var(--surface-200)',
          300: 'var(--surface-300)',
          400: 'var(--surface-400)',
          500: 'var(--surface-500)',
        },
        background: 'var(--surface-0)',
        card: 'var(--card)',
        foreground: 'var(--foreground)',
        border: 'var(--border-color)',
        sidebar: 'var(--sidebar)',
        // 语义化颜色
        success: {
          DEFAULT: '#10b981',
          light: '#d1fae5',
          dark: '#065f46',
          50: '#ecfdf5',
          500: '#10b981',
          600: '#059669',
        },
        warning: {
          DEFAULT: '#f59e0b',
          light: '#fef3c7',
          dark: '#92400e',
          50: '#fffbeb',
          500: '#f59e0b',
          600: '#d97706',
        },
        danger: {
          DEFAULT: '#ef4444',
          light: '#fee2e2',
          dark: '#991b1b',
          50: '#fef2f2',
          500: '#ef4444',
          600: '#dc2626',
        },
        info: {
          DEFAULT: '#3b82f6',
          light: '#dbeafe',
          dark: '#1e40af',
          50: '#eff6ff',
          500: '#3b82f6',
          600: '#2563eb',
        },
      },
      // 间距系统
      spacing: {
        '4.5': '1.125rem',
        '13': '3.25rem',
        '15': '3.75rem',
        '18': '4.5rem',
        '22': '5.5rem',
        '26': '6.5rem',
      },
      // 字体系统（飞书：系统中文字体优先）
      fontFamily: {
        sans: [
          'PingFang SC',
          'Hiragino Sans GB',
          'Microsoft YaHei',
          '-apple-system',
          'BlinkMacSystemFont',
          'Segoe UI',
          'Roboto',
          'Helvetica Neue',
          'Arial',
          'sans-serif',
        ],
        display: [
          'PingFang SC',
          'Hiragino Sans GB',
          'Microsoft YaHei',
          '-apple-system',
          'sans-serif',
        ],
        mono: ['JetBrains Mono', 'SF Mono', 'Consolas', 'monospace'],
      },
      fontSize: {
        '2xs': ['0.625rem', { lineHeight: '1rem' }],
      },
      // 边框圆角
      borderRadius: {
        '4xl': '2rem',
        '5xl': '2.5rem',
      },
      // 阴影系统（飞书：极轻或无阴影）
      boxShadow: {
        'glow-sm': '0 0 0 1px rgba(51, 112, 255, 0.08)',
        'glow': '0 0 0 1px rgba(51, 112, 255, 0.12)',
        'glow-lg': '0 0 0 1px rgba(51, 112, 255, 0.16)',
        'inner-glow': 'inset 0 0 0 1px rgba(51, 112, 255, 0.08)',
        'elevation-1': '0 1px 2px rgba(31, 35, 41, 0.04)',
        'elevation-2': '0 1px 2px rgba(31, 35, 41, 0.04)',
        'elevation-3': '0 1px 2px rgba(31, 35, 41, 0.06)',
        'elevation-4': '0 1px 2px rgba(31, 35, 41, 0.06)',
        'none': 'none',
      },
      // 动画时长
      transitionDuration: {
        '250': '250ms',
        '350': '350ms',
        '400': '400ms',
      },
      // 动画曲线
      transitionTimingFunction: {
        'spring': 'cubic-bezier(0.175, 0.885, 0.32, 1.275)',
        'smooth': 'cubic-bezier(0.4, 0, 0.2, 1)',
        'snappy': 'cubic-bezier(0.2, 0, 0, 1)',
      },
      // 动画
      animation: {
        'fade-in': 'fadeIn 0.5s ease-out',
        'slide-up': 'slideUp 0.4s ease-out',
        'slide-down': 'slideDown 0.4s ease-out',
        'scale-in': 'scaleIn 0.3s ease-out',
        'shimmer': 'shimmer 2s infinite linear',
        'pulse-glow': 'pulseGlow 2s infinite',
        'float': 'float 6s ease-in-out infinite',
        'spin-slow': 'spin 3s linear infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        slideDown: {
          '0%': { opacity: '0', transform: 'translateY(-10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        scaleIn: {
          '0%': { opacity: '0', transform: 'scale(0.95)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
        pulseGlow: {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.5' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-10px)' },
        },
      },
      // 背景
      backgroundImage: {
        'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
        'gradient-conic': 'conic-gradient(from 180deg at 50% 50%, var(--tw-gradient-stops))',
        'grid-pattern': 'linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px)',
      },
      // 毛玻璃效果
      backdropBlur: {
        xs: '2px',
      },
    },
  },
  plugins: [
    forms,
    typography,
    tailwindcssAnimate,
  ],
}
