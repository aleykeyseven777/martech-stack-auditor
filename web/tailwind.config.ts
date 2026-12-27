import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: "#0F2A43",
        teal: { DEFAULT: "#17A2A6", dark: "#0E7C7F" },
        coral: "#E4572E",
        success: "#2E9E5B",
        amber: "#E8A33D",
        grey: "#6B7785",
        lgrey: "#E7EBEF",
        bg: "#F6F8FA",
      },
    },
  },
  plugins: [],
};
export default config;
