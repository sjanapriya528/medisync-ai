/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: "#20243A",
        lavender: "#A99BD8",
        lilac: "#EAE5F5",
        ivory: "#FAF9F6",
        slate: "#74788A",
        coral: "#E9A39A",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};
