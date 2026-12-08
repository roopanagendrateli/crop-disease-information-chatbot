import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Karnataka Crop Disease Advisory Chatbot",
  description:
    "Sourced crop disease advisory with live Open-Meteo weather and safety screening for Karnataka farmers.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
