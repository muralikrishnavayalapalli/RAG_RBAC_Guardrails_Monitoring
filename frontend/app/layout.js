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
