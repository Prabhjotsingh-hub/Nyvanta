import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./features/**/*.{ts,tsx}",
    "./hooks/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eef2f7",
          100: "#d6e0ec",
          700: "#1e3a5f",
          800: "#162d4a",
          900: "#0f1f33",
        },
        gold: {
          500: "#b8903b",
          600: "#9c782f",
        },
      },
    },
  },
  plugins: [],
};

export default config;
