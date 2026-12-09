export default function EstadoServidor({ estado }: { estado: string }) {
  const online = estado?.toLowerCase() === 'online';
  const clases = online
    ? 'text-green-500 bg-green-500/10 border-green-500/20'
    : 'text-red-500 bg-red-500/10 border-red-500/20';
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2 py-1 rounded border ${clases}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${online ? 'bg-green-500' : 'bg-red-500'}`}></span>
      {online ? 'Online' : 'Offline'}
    </span>
  );
}
