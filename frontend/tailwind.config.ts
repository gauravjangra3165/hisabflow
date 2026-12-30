import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#071120",
          900: "#0A192F",
          800: "#0F2544",
          700: "#17345E",
          600: "#244A80",
          500: "#3564A6",
          100: "#E8EFF8",
          50: "#F4F7FC",
        },
        surface: {
          DEFAULT: "#FFFFFF",
          canvas: "#F6F8FB",
          muted: "#F1F5F9",
        },
        positive: {
          DEFAULT: "#059669",
          soft: "#ECFDF5",
          border: "#A7F3D0",
        },
        negative: {
          DEFAULT: "#DC2626",
          soft: "#FEF2F2",
          border: "#FECACA",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          '"Helvetica Neue"',
          "Arial",
          "sans-serif",
        ],
      },
      boxShadow: {
        card: "0 1px 2px rgba(10, 25, 47, 0.04), 0 4px 12px rgba(10, 25, 47, 0.03)",
        elevated: "0 10px 30px rgba(10, 25, 47, 0.08)",
      },
    },
  },
  plugins: [],
};

export default config;
