"use client";

import { useTheme } from "next-themes";
import { Moon, Sun } from "lucide-react";

import { useEsCliente } from "@/services/sesion";

export default function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  // El tema solo se conoce en el navegador: hasta entonces no se pinta el botón
  const esCliente = useEsCliente();

  if (!esCliente) return null;

  return (
    <button
      onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
      className="p-2 rounded-lg bg-gray-200 dark:bg-gray-800 text-gray-800 dark:text-gray-200 hover:bg-gray-300 dark:hover:bg-gray-700 transition-colors"
      aria-label="Cambiar tema"
    >
      {resolvedTheme === "dark" ? <Sun size={20} /> : <Moon size={20} />}
    </button>
  );
}
