/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17212b",
        muted: "#667482",
        canvas: "#f4f7fa",
        brand: "#245bdb",
      },
      boxShadow: {
        panel: "0 20px 60px rgba(23, 33, 43, 0.08)",
      },
    },
  },
  plugins: [],
};
