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
Con `--sin-servicios` (o `SMI_SIN_SERVICIOS=1`) no envía la lista de servicios del sistema.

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

## 5. Servicios del sistema

Además de las métricas, el agente envía cada minuto la lista de servicios del equipo con su estado
y su tipo de arranque, para que en el panel se puedan elegir los que se vigilan:

- **Linux:** unidades de systemd (`systemctl list-units` y `list-unit-files`). Se incluyen las cargadas
  y las instaladas que se pueden habilitar aunque estén paradas. Sin systemd no se envía nada.
- **Windows:** servicios de Windows (`psutil.win_service_iter`).

No hace falta ejecutar el agente como administrador para leerlos. En el menú de la bandeja se puede
desactivar con **Enviar la lista de servicios del sistema**; sin interfaz, con `--sin-servicios`.
Si el backend todavía no admite servicios, el agente lo indica una vez y sigue enviando métricas.

## 6. Generar un ejecutable

```bash
pip install pyinstaller
pyinstaller agente.spec          # Resultado en dist/
```

PyInstaller no compila para otro sistema: genera el `.exe` en Windows y el binario de Linux en Linux.

## Notas

- La latencia se mide con un `ping` a `8.8.8.8` (se puede cambiar con la variable `SMI_PING_HOST`).
  Si el ping falla o está bloqueado, se envía vacía en lugar de 0.
- La RAM se envía como memoria ocupada y memoria total, y el backend calcula el porcentaje que
  se compara con el umbral del servidor.
