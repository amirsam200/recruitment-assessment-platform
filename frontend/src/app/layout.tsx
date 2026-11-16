
import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "آزمون استخدامی | Okala",
  description: "سامانه آزمون استخدامی اُکالا",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fa" dir="rtl">
      <body>
        <main>{children}</main>
      </body>
    </html>
  );
}
