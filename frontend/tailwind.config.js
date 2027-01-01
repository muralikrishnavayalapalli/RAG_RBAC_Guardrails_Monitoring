/** @type {import('tailwindcss').Config} */
module.exports = {
 content: ["./app/**/*.js", "./components/**/*.js"],
 theme: { extend: { colors: {
  canvas: "var(--background)", sidebar: "var(--sidebar)", soft: "var(--soft)", surface: "var(--surface)", border: "var(--border)",
  text: "var(--text)", muted: "var(--muted)", accent: "var(--accent)",
  accentHover: "var(--accent-hover)", error: "var(--error)", marker: "var(--marker)", warn: "var(--warn)",
 }, fontFamily: { sans: "var(--sans)", document: "var(--serif)" } } },
 plugins: [],
};
