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
        obsidian: {
          950: "#070A12",
          900: "#090D16",
          850: "#0E1422",
          800: "#131B2E",
          700: "#1E2942",
        },
        fluent: {
          emerald: "#10B981",
          indigo: "#6366F1",
          cyan: "#06B6D4",
          amber: "#F59E0B",
        },
      },
    },
  },
  plugins: [],
};

export default config;
