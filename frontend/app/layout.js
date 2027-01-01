import "@fontsource-variable/public-sans";
import "@fontsource-variable/source-serif-4";
import "./globals.css";

export const metadata = {
  title: "Knowledge Desk",
  description: "Ask about company documents. You see only what your role may read.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
