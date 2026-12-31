import "./globals.css";

export const metadata = {
  title: "Company Knowledge Assistant",
  description: "Secure role-aware company knowledge assistant",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
