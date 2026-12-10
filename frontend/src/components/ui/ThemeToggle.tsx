"use client";

import { useTheme } from "next-themes";
import { Moon, Sun } from "lucide-react";

import { useEsCliente } from "@/services/sesion";

export default function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  // El tema solo se conoce en el navegador: hasta entonces no se pinta el botón
  const esCliente = useEsCliente();

  if (!esCliente) return <span className="h-9 w-9" />;

  const oscuro = resolvedTheme === "dark";
  return (
    <button
      onClick={() => setTheme(oscuro ? "light" : "dark")}
      className="btn-icono border border-border"
      aria-label={oscuro ? "Cambiar a tema claro" : "Cambiar a tema oscuro"}
      title={oscuro ? "Tema claro" : "Tema oscuro"}
    >
      {oscuro ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  );
}
