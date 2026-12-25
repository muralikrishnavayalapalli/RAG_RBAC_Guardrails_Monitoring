/** @type {import('tailwindcss').Config} */
module.exports = {
 content: ["./app/**/*.{js,jsx}"],
 theme: { extend: { colors: {
  canvas: "var(--background)", surface: "var(--surface)", border: "var(--border)",
  text: "var(--text)", muted: "var(--muted)", accent: "var(--accent)",
  accentHover: "var(--accent-hover)", userBubble: "var(--user-bubble)", error: "var(--error)",
 } } },
 plugins: [],
};
