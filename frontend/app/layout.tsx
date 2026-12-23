import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sağlık Asistanı",
  description: "Sesli sağlık asistanı",
};

export const viewport: Viewport = { themeColor: "#0b4f6c" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="de">
      <body>{children}</body>
    </html>
  );
}
