import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        accent: {
          DEFAULT: "#1D4ED8",
          hover: "#1E40AF",
        },
      },
    },
  },
  plugins: [],
};

export default config;
