# Agente de SMI

Recoge cada 5 segundos el uso de CPU, RAM, discos y la latencia de red del equipo y lo envía al backend.

## 1. Datos que necesitas

En el panel web, **Servidores → Añadir Servidor** registra la máquina. El panel te muestra:

- **URL de la API**: por ejemplo `https://api-monitor-tfg.onrender.com/api/metricas/`.
  Si pones solo el dominio, el agente completa el resto de la ruta.
- **Token de acceso**: solo se muestra una vez. Si lo pierdes, pulsa el botón de la llave en el inventario
  para generar uno nuevo; el token anterior deja de funcionar y el histórico se conserva.

## 2. Equipo con escritorio (Windows / Linux)

```bash
python -m venv venv
source venv/bin/activate          # En Windows: venv\Scripts\activate
pip install -r requirements.txt
python agente.py
```

Aparece un icono en la bandeja del sistema. La primera vez se abre la ventana de configuración:
pega la URL y el token, y el agente empieza a enviar. En el menú del icono puedes:

- Ver el historial de envíos.
- Pausar o reanudar la recolección.
- **Empezar a recoger al abrir el agente** (activado por defecto).
- **Abrir el agente al iniciar sesión**: crea `~/.config/autostart/smi-agente.desktop` en Linux o
  una entrada en `HKCU\...\Run` en Windows.
- **Enviar la lista de servicios** e **Incluir los contenedores de Docker** (activados por defecto).
- **Permitir acciones desde el panel** (desactivado por defecto; ver sección 6).

Cerrar el historial o la configuración (con Esc o con la X) no cierra el agente: sigue en la bandeja
hasta que eliges **Salir**. Las opciones de la tabla de la sección 3 también valen con la bandeja, por
ejemplo `python agente.py --permitir-acciones`: se aplican a esa ejecución, sin cambiar lo guardado en
el menú. `--url` y `--token` solo se usan con `--sin-interfaz`.

En Linux el token se guarda en `~/.config/MiTFG/AgenteMonitorizacion.conf` con permisos `600`.

**Hyprland, Sway y otros gestores en mosaico:** no leen la carpeta `autostart`. Añade el agente a tu
configuración, por ejemplo en `hyprland.conf`:

```
exec-once = /ruta/al/agente/venv/bin/python /ruta/al/agente/agente.py
```

Las ventanas del agente tienen tamaño fijo, así que se muestran flotando en el centro.

## 3. Servidor sin escritorio (modo sin interfaz)

No necesita PyQt6:

```bash
pip install psutil requests
python agente.py --sin-interfaz --url https://api-monitor-tfg.onrender.com --token TU_TOKEN
```

También lee las variables de entorno `SMI_API_URL` y `SMI_TOKEN`. Los mensajes salen por la consola.
`agente.py` necesita la carpeta `smi_agente/` a su lado: copia las dos al servidor.

| Opción | Variable | Efecto |
|---|---|---|
| `--sin-servicios` | `SMI_SIN_SERVICIOS=1` | No envía servicios ni ejecuta comprobaciones HTTP |
| `--sin-docker` | `SMI_SIN_DOCKER=1` | No incluye los contenedores de Docker |
| `--kubernetes` | `SMI_KUBERNETES=1` | Informa de los workloads del clúster (ver sección 5) |
| `--kube-contexto CTX` | `SMI_KUBE_CONTEXTO` | Contexto del kubeconfig que se usa |
| `--kube-incluir-sistema` | | Incluye `kube-system` y similares |
| `--permitir-acciones` | `SMI_PERMITIR_ACCIONES=1` | Permite reiniciar, parar y arrancar desde el panel (sección 6) |

### Como servicio de systemd

`/etc/systemd/system/smi-agente.service`:

```ini
[Unit]
Description=Agente de monitorizacion SMI
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/opt/smi-agente/venv/bin/python /opt/smi-agente/agente.py --sin-interfaz
EnvironmentFile=/etc/smi-agente.env
Restart=always
RestartSec=10
# Usuario sin privilegios: basta para vigilar. Para leer Docker añade SupplementaryGroups=docker;
# para reiniciar servicios de systemd desde el panel hay que quitar DynamicUser (ejecutar como root)
DynamicUser=yes

[Install]
WantedBy=multi-user.target
```

`/etc/smi-agente.env`, con permisos `600` y propiedad de root:

```
SMI_API_URL=https://api-monitor-tfg.onrender.com/api/metricas/
SMI_TOKEN=TU_TOKEN
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now smi-agente
journalctl -u smi-agente -f      # ver los envíos
```

## 4. Qué ocurre si se pierde la conexión

Si el backend no responde, el agente guarda las lecturas (hasta 1 hora) y las reenvía con su hora
original al recuperar la conexión, así que en las gráficas no queda un hueco. Las lecturas reenviadas
no generan alertas, porque ya no son actuales. Si el token no es válido, el agente lo indica y no guarda nada.

## 5. Servicios: sistema, Docker, Kubernetes y comprobaciones HTTP

Además de las métricas, el agente envía cada minuto la lista de servicios con su estado (activo,
degradado, detenido, fallido...) para que en el panel se elijan los que se vigilan. Cada fuente se lee
por separado: si una falla (p. ej. Docker sin permisos), las demás se siguen enviando y los servicios
vigilados de esa fuente conservan su último estado en lugar de dar una falsa alarma.

- **Sistema.** Linux: unidades de systemd (`systemctl list-units` y `list-unit-files`), incluidas las
  instaladas aunque estén paradas. Windows: servicios de Windows (`psutil.win_service_iter`).
- **Docker y Compose.** Con la CLI de `docker` (`docker ps` + `docker inspect`), si está instalada. Los
  contenedores de Compose se agrupan como `proyecto/servicio`: las réplicas `tienda-web-1` y
  `tienda-web-2` son un solo servicio `tienda/web`. Se indica la imagen, las réplicas en marcha, los
  reinicios y el healthcheck: un contenedor *unhealthy* o una réplica caída cuenta como **degradado**.
  El usuario del agente debe estar en el grupo `docker`. Se desactiva con `--sin-docker`.
- **Kubernetes.** Con `--kubernetes`, deployments, statefulsets y daemonsets como
  `espacio/tipo/nombre`, usando `kubectl` (el kubeconfig habitual o, dentro del clúster, la cuenta de
  servicio del pod). Estado según las réplicas listas y los pods: `CrashLoopBackOff`, imágenes que no se
  descargan o pods sin nodo cuentan como fallo; un despliegue en curso, como *recargando*.
  Los workloads son del clúster y no de una máquina: da de alta el clúster como un servidor más en el
  panel y activa `--kubernetes` en **un solo** agente (no en cada nodo). Permisos mínimos en
  [`kubernetes/smi-agente-rbac.yaml`](kubernetes/smi-agente-rbac.yaml).
- **Comprobaciones HTTP.** Se definen en el panel (Servidores → servicios → pestaña HTTP) y el agente
  las recibe en la respuesta de su informe. Las pide desde el propio servidor, así que sirven
  direcciones internas como `http://localhost:8080/health`: sin respuesta o con un código inesperado,
  **fallido**; más lenta que la latencia máxima, **degradado**. Solo se mira el código y el tiempo de
  respuesta; el contenido no se lee ni se envía.

No hace falta ejecutar el agente como administrador para leer nada de esto. En la bandeja hay opciones
para desactivar el envío de servicios y los contenedores de Docker. Si el backend es anterior a la 1.3,
el agente solo envía los servicios del sistema.

## 6. Acciones remotas (reiniciar, parar, arrancar)

Con `--permitir-acciones` (o la opción del menú de la bandeja, que pide confirmación), los
administradores pueden reiniciar, parar y arrancar desde el panel los servicios **vigilados** de este
equipo. **Están desactivadas por defecto.**

El agente anuncia qué acciones admite cada servicio dentro de su lista de servicios, así que también
tiene que estar activado **Enviar la lista de servicios** (sin `--sin-servicios`). Al permitir las
acciones desde el menú se activa también ese envío; si después lo desactivas, el agente avisa en el
historial. Para actuar sobre contenedores, deja marcado **Incluir los contenedores de Docker**.

El agente nunca abre puertos ni escucha conexiones: las órdenes viajan en la respuesta a su envío de
métricas (cada 5 s), así que funciona detrás de NAT o de un cortafuegos. Las ejecuta en un hilo aparte y
devuelve el resultado, que queda en el historial del panel con el usuario que la pidió.

| Origen | Reiniciar | Parar | Arrancar | Permiso necesario |
|---|---|---|---|---|
| Sistema (Linux) | `systemctl restart` | `systemctl stop` | `systemctl start` | Ejecutar el agente como root |
| Docker | `docker restart` | `docker stop` | `docker start` | Grupo `docker` |
| Kubernetes | `kubectl rollout restart` | Escala a 0 réplicas | Restaura las réplicas | ClusterRole `smi-agente-acciones` |

En Windows, por ahora, los servicios solo se vigilan. Los daemonsets solo se pueden reiniciar.

Riesgos y medidas: quien controle una cuenta de administrador del panel podría parar servicios de tus
servidores. Para limitarlo:

- El agente solo actúa sobre servicios de su propia lista actual y con las acciones que él mismo
  anuncia; el backend solo acepta acciones de administradores sobre servicios vigilados.
- Nunca toca servicios cuya parada dejaría el equipo inaccesible o sin agente: `ssh`/`sshd`, `dbus`,
  `systemd-*`, red, Docker/containerd, kubelet/k3s y el propio agente. Ni `kube-system`.
- Ejecuta los comandos con listas de argumentos (nunca una shell) y valida los nombres.
- Una acción en curso por servicio, un máximo por servidor, y caducan si el agente no las recoge en
  2 minutos. Cada orden se entrega una sola vez y el resultado solo se acepta del agente del servidor.
- Parar un servicio desde el panel no genera una alerta (sí si vuelve a caer después de arrancarlo).

## 7. Generar un ejecutable

```bash
pip install pyinstaller
pyinstaller agente.spec          # Resultado en dist/
```

PyInstaller no compila para otro sistema: genera el `.exe` en Windows y el binario de Linux en Linux.
El paquete `smi_agente/` se incluye solo, al seguir los imports de `agente.py`.

## 8. Pruebas

```bash
pip install psutil requests pytest
pytest -q test        # desde la carpeta agente/; no necesitan Docker, Kubernetes ni PyQt6
```

## Notas

- La latencia se mide con un `ping` a `8.8.8.8` (se puede cambiar con la variable `SMI_PING_HOST`).
  Si el ping falla o está bloqueado, se envía vacía en lugar de 0.
- La RAM se envía como memoria ocupada y memoria total, y el backend calcula el porcentaje que
  se compara con el umbral del servidor.
