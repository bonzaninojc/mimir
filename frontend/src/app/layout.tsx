import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Mimir · Development Orchestrator",
  description: "Orquestração local de desenvolvimento com IA",
};
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
