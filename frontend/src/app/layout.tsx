import type { Metadata } from "next";

import "./globals.css";
import { ThemeProvider } from "../components/ui/ThemeProvider";

export const metadata: Metadata = {
  title: "SMI - Sistema de Monitorización de Infraestructura",
  description: "Panel centralizado de monitorización de servidores, métricas y alertas.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="es" suppressHydrationWarning>
      <body>
        <ThemeProvider>
          {children}
        </ThemeProvider>
      </body>
    </html>
  );
}
