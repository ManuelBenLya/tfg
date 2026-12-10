import Link from 'next/link';
import { Activity, ArrowRight, BellRing, Building2, ListChecks, Mail, SlidersHorizontal } from 'lucide-react';

import { EstadoServicio, EstadoServidor } from '@/components/ui/Estado';
import ThemeToggle from '@/components/ui/ThemeToggle';

const PASOS = [
  {
    numero: '01',
    titulo: 'Instala el agente',
    texto: 'Un script de Python para Windows o Linux, con icono en la bandeja o como servicio sin escritorio. Lee CPU, RAM, discos, latencia y servicios del sistema.',
  },
  {
    numero: '02',
    titulo: 'Conéctalo con su token',
    texto: 'Cada servidor tiene un token propio. El agente envía una lectura cada 5 segundos y guarda las que no puede enviar para reenviarlas al recuperar la conexión.',
  },
  {
    numero: '03',
    titulo: 'Recibe los avisos',
    texto: 'Cuando un problema se mantiene o falla un servicio vigilado se abre una alerta, se avisa por correo, Discord o Slack, y se avisa otra vez cuando se resuelve.',
  },
];

const CARACTERISTICAS = [
  { icono: Building2, titulo: 'Una cuenta por empresa', texto: 'Los servidores, métricas y alertas de cada empresa están aislados de las demás.' },
  { icono: SlidersHorizontal, titulo: 'Reglas por servidor', texto: 'Límites de aviso y crítico para CPU, RAM, disco y latencia, y cuánto tiempo deben superarse para alertar.' },
  { icono: ListChecks, titulo: 'Servicios vigilados', texto: 'Elige qué servicios importan (nginx, postgresql...) y entérate si se detienen.' },
  { icono: BellRing, titulo: 'Roles y avisos', texto: 'Administradores y técnicos con servidores asignados; avisos multicanal.' },
];

function Consola() {
  const filas: { nombre: string; estado: 'activo' | 'fallido' | 'detenido' }[] = [
    { nombre: 'nginx', estado: 'activo' },
    { nombre: 'postgresql', estado: 'fallido' },
    { nombre: 'redis-server', estado: 'activo' },
    { nombre: 'cron', estado: 'activo' },
  ];
  return (
    <div className="panel w-full max-w-md overflow-hidden shadow-2xl shadow-black/30" aria-hidden="true">
      <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
        <span className="font-mono text-[13px] text-title">srv-web-01</span>
        <EstadoServidor estado="Online" />
      </div>
      <div className="grid grid-cols-3 border-b border-border">
        {[['CPU', '27,9 %'], ['RAM', '61,2 %'], ['LAT.', '18 ms']].map(([etiqueta, valor]) => (
          <div key={etiqueta} className="flex flex-col gap-1 border-r border-border px-4 py-3 last:border-r-0">
            <span className="etiqueta">{etiqueta}</span>
            <span className="font-mono text-lg text-title">{valor}</span>
          </div>
        ))}
      </div>
      <ul className="flex flex-col px-4 py-2">
        {filas.map((fila) => (
          <li key={fila.nombre} className="flex items-center justify-between border-b border-border py-2 last:border-b-0">
            <span className={`font-mono text-[13px] ${fila.estado === 'fallido' ? 'text-danger' : 'text-text'}`}>{fila.nombre}</span>
            <EstadoServicio estado={fila.estado} />
          </li>
        ))}
      </ul>
      <div className="border-t border-warn/30 bg-warn/10 px-4 py-2 font-mono text-[11px] text-warn">
        ● Servicio vigilado postgresql ha fallado (antes: activo)
      </div>
    </div>
  );
}

export default function Home() {
  return (
    <div className="min-h-screen bg-body">
      <nav className="sticky top-0 z-40 border-b border-border bg-body/85 px-6 py-3 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Activity size={20} className="text-main" aria-hidden="true" />
            <span className="font-mono text-lg font-bold tracking-[0.06em] text-title">SMI</span>
          </div>
          <div className="flex items-center gap-2.5">
            <ThemeToggle />
            <Link href="/login" className="btn-primario">
              Acceder <ArrowRight size={15} aria-hidden="true" />
            </Link>
          </div>
        </div>
      </nav>

      <main>
        <section className="border-b border-border px-6 py-16 sm:py-24">
          <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[1.1fr_1fr]">
            <div className="flex flex-col gap-6">
              <span className="etiqueta tracking-[0.12em] text-main">Monitorización de infraestructura</span>
              <h1 className="text-4xl font-semibold leading-[1.1] tracking-tight text-title sm:text-5xl">
                Tus servidores, sus servicios y sus alertas en un solo panel.
              </h1>
              <p className="max-w-xl text-lg leading-relaxed text-light">
                SMI recoge las métricas de cada máquina, vigila los servicios que elijas y avisa a tu equipo
                cuando algo se sale de lo normal.
              </p>
              <div className="flex flex-wrap gap-3 pt-2">
                <Link href="/login" className="btn-primario px-5 py-2.5">
                  Acceder al panel <ArrowRight size={15} aria-hidden="true" />
                </Link>
                <a href="#como-funciona" className="btn-secundario px-5 py-2.5">Cómo funciona</a>
              </div>
            </div>
            <div className="flex justify-center lg:justify-end">
              <Consola />
            </div>
          </div>
        </section>

        <section id="como-funciona" className="border-b border-border px-6 py-16">
          <div className="mx-auto flex max-w-6xl flex-col gap-8">
            <div className="flex flex-col gap-2">
              <span className="etiqueta">Cómo funciona</span>
              <h2 className="text-2xl font-semibold text-title">De la instalación a la primera alerta</h2>
            </div>
            <ol className="grid gap-4 md:grid-cols-3">
              {PASOS.map((paso) => (
                <li key={paso.numero} className="panel flex flex-col gap-3 p-5">
                  <span className="font-mono text-sm text-main">{paso.numero}</span>
                  <h3 className="font-medium text-title">{paso.titulo}</h3>
                  <p className="text-sm leading-relaxed text-light">{paso.texto}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="border-b border-border px-6 py-16">
          <div className="mx-auto grid max-w-6xl gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {CARACTERISTICAS.map(({ icono: Icono, titulo, texto }) => (
              <div key={titulo} className="flex flex-col gap-2.5 border-l border-border pl-4">
                <Icono size={18} className="text-main" aria-hidden="true" />
                <h3 className="text-sm font-medium text-title">{titulo}</h3>
                <p className="text-sm leading-relaxed text-light">{texto}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="contacto" className="px-6 py-16">
          <div className="panel mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 p-6 sm:p-8 md:flex-row md:items-center">
            <div className="flex max-w-2xl flex-col gap-2">
              <h2 className="text-xl font-semibold text-title">Acceso solo para empresas dadas de alta</h2>
              <p className="text-sm leading-relaxed text-light">
                No hay registro público. Cada empresa recibe una cuenta de administrador, que después crea las de su equipo.
                Si quieres usar SMI, escríbenos y te daremos de alta.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <a href="mailto:soporte@smi.com" className="btn-secundario">
                <Mail size={15} aria-hidden="true" /> soporte@smi.com
              </a>
              <Link href="/login" className="btn-primario">Iniciar sesión</Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-border px-6 py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 font-mono text-[11px] uppercase tracking-[0.08em] text-light sm:flex-row">
          <span>SMI · Sistema de Monitorización de Infraestructura</span>
          <span>TFG 2026</span>
        </div>
      </footer>
    </div>
  );
}
