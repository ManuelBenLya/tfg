# SMI — Sistema Centralizado de Supervisión de Infraestructuras IT

![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-black?style=flat-square&logo=next.js&logoColor=white)
![TimescaleDB](https://img.shields.io/badge/TimescaleDB-PostgreSQL_15-fdb515?style=flat-square&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5.0-3178C6?style=flat-square&logo=typescript&logoColor=white)

Plataforma integral y escalable para la monitorización en tiempo real de servidores e infraestructura de red, bajo un modelo **SaaS B2B Multi-Tenant**. Proporciona telemetría continua de hardware, supervisión de carpetas críticas, detección de anomalías con alertas multicanal, generación de reportes ejecutivos en PDF y visualización avanzada mediante un cuadro de mando web interactivo.

---

## Índice

1. [Descripción del Proyecto](#1-descripción-del-proyecto)
2. [Características Principales](#2-características-principales)
3. [Arquitectura del Sistema y Stack Tecnológico](#3-arquitectura-del-sistema-y-stack-tecnológico)
4. [Estructura del Repositorio](#4-estructura-del-repositorio)
5. [Requisitos Previos y Consideraciones Especiales](#5-requisitos-previos-y-consideraciones-especiales)
6. [Instalación y Despliegue](#6-instalación-y-despliegue)
   - [6.1 Despliegue Rápido con Docker Compose (Recomendado)](#61-despliegue-rápido-con-docker-compose-recomendado)
   - [6.2 Despliegue Manual / Entorno de Desarrollo Local](#62-despliegue-manual--entorno-de-desarrollo-local)
     - [Base de Datos (TimescaleDB / PostgreSQL)](#a-base-de-datos)
     - [Backend (FastAPI)](#b-backend)
     - [Frontend (Next.js)](#c-frontend)
     - [Agente Recolector (Python / PyQt6)](#d-agente-recolector)
7. [Guía de Uso Rápido](#7-guía-de-uso-rápido)
   - [7.1 Creación de Empresa y Primer Administrador](#71-creación-de-empresa-y-primer-administrador)
   - [7.2 Alta de Servidores y Token de Autenticación](#72-alta-de-servidores-y-token-de-autenticación)
   - [7.3 Conexión del Agente Recolector](#73-conexión-del-agente-recolector)
   - [7.4 Cuadro de Mando y Telemetría](#74-cuadro-de-mando-y-telemetría)
   - [7.5 Configuración de Alertas y Notificaciones](#75-configuración-de-alertas-y-notificaciones)
   - [7.6 Cuentas y Contraseñas](#76-cuentas-y-contraseñas)
   - [7.7 Registro de Auditoría](#77-registro-de-auditoría)
8. [Variables de Entorno](#8-variables-de-entorno)
9. [Pruebas e Integración Continua](#9-pruebas-e-integración-continua)
10. [Autor](#10-autor)

---

## 1. Descripción del Proyecto

El **Sistema Centralizado de Supervisión de Infraestructuras IT (SMI)** nace como solución a la dispersión de métricas técnicas y a la falta de herramientas de monitorización ligeras y accesibles para entornos corporativos y PYMEs.

El ecosistema conecta tres capas complementarias:
1. **Agentes Ligeros de Telemetría:** Clientes multiplataforma que se ejecutan en segundo plano en los servidores a supervisar, extrayendo métricas sin penalizar el rendimiento del sistema anfitrión.
2. **Backend Centralizado:** API REST asíncrona de alto rendimiento que valida, procesa y almacena series temporales optimizadas, evaluando tras cada lectura si un problema se mantiene el tiempo suficiente para abrir, agravar o resolver una alerta.
3. **Frontend Web:** Panel de administración interactivo y reactivo que traduce los datos brutos en gráficas comprensibles, resúmenes de salud y herramientas de toma de decisiones.

---

## 2. Características Principales

- **Telemetría de Hardware en Tiempo Real:** Monitorización de consumo de CPU (%), memoria RAM en uso (% sobre la memoria total del equipo), porcentaje general de disco, espacio libre y latencia de red hacia destinos clave mediante sondeo ICMP.
- **Supervisión de Almacenamiento Granular:** Medición del tamaño de directorios críticos del sistema operativo, motores de bases de datos y carpetas de registros (*logs*).
- **Arquitectura SaaS Multi-Tenant Estricta:** Aislamiento lógico de empresas mediante identificadores únicos (`UUID`), garantizando la privacidad de los datos entre diferentes organizaciones.
- **Control de Acceso Basado en Roles (RBAC):** Perfiles diferenciados de Administrador (ve y gestiona todos los servidores, empleados y el SMTP de la empresa) y Técnico (supervisa solo los servidores que se le asignan).
- **Servicios Vigilados:** El agente envía cada minuto los servicios del equipo de cuatro orígenes: **sistema** (systemd o servicios de Windows), **Docker/Compose** (agrupados por servicio de Compose, con réplicas, reinicios y healthcheck), **Kubernetes** (deployments, statefulsets y daemonsets, con réplicas listas y pods en `CrashLoopBackOff`) y **comprobaciones HTTP** definidas en el panel y ejecutadas desde el propio servidor. Estados: activo, degradado (funciona a medias), detenido, fallido, iniciándose, deteniéndose, recargando o pausado. Desde el panel se eligen los importantes; si alguno se degrada (aviso) o falla, se detiene o desaparece (crítico), se abre una alerta, que se resuelve sola cuando el servicio lleva dos minutos activo. Un servicio que se reinicia en bucle es una sola alerta mientras dure.
- **Acciones remotas:** Los administradores pueden reiniciar, parar y arrancar los servicios vigilados desde la página **Servicios** (systemctl, docker o kubectl). Desactivadas por defecto en el agente (`--permitir-acciones`); el agente no abre puertos: recoge las órdenes en la respuesta de su envío de métricas. Cada acción queda en un historial con el usuario, la hora y el resultado. Riesgos y medidas en [agente/README.md](agente/README.md#6-acciones-remotas-reiniciar-parar-arrancar).
- **Sistema de Alertas con ciclo de vida:** Cada alerta es un problema con principio y fin. Se abre cuando una métrica supera su límite **de forma sostenida** (al menos el 90 % de las lecturas durante la duración configurada, 5 minutos por defecto; un pico suelto no alerta), cuando falla un servicio vigilado o cuando el agente deja de enviar datos más de 2 minutos. Cada métrica tiene un límite de **aviso** y otro **crítico** por servidor; una alerta puede subir de aviso a crítico y **se resuelve sola** cuando el problema pasa el mismo tiempo por debajo del límite. Solo hay una alerta activa por problema (nada de repeticiones cada pocos minutos). Cualquiera con acceso al servidor puede **reconocerla** ("lo estoy mirando") o resolverla a mano, y los administradores pueden **silenciar** un servidor durante un mantenimiento. Notificaciones multicanal al abrirse, al agravarse y al resolverse:
  - Correo electrónico corporativo (configuración SMTP propia por empresa).
  - Webhooks de Discord.
  - Webhooks de Slack.
- **Umbrales dinámicos (anomalías):** Además de los límites fijos, el sistema aprende qué es normal en cada servidor según la hora: cada hora recalcula, con las medias de 10 minutos de los últimos 28 días, los percentiles 5, 50 y 95 de CPU, RAM y latencia en 48 franjas (cada hora del día, laborables y fines de semana por separado, en hora peninsular). Si la media de los últimos 10 minutos se sale de lo normal para esa hora (más allá de `q95 + k·(q95 − q50)`, con `k` según la sensibilidad baja, media o alta) y supera un mínimo absoluto (CPU 30 %, RAM 50 %, latencia 100 ms), se abre un **aviso de anomalía** aunque no se llegue al límite de aviso; si después se supera el límite crítico, la misma alerta sube a crítico. Una franja se usa cuando tiene al menos 30 muestras de 5 días distintos; las franjas **irregulares** (un servidor que a esa hora unos días está al 5 % y otros al 90 %) no generan anomalías y quedan vigiladas solo por los límites fijos. Con un servidor elegido, las gráficas del panel muestran la banda de lo normal y el límite crítico.
- **Agente con Bandeja del Sistema (System Tray):** Aplicación de escritorio desarrollada con PyQt6 que incluye interfaz gráfica minimalista de configuración y opción de empaquetado como ejecutable binario autónomo (`.exe` o binario ELF) mediante PyInstaller. Incluye un **modo sin interfaz** para servidores (instalable como servicio de systemd), arranque automático con la sesión y almacenamiento de las lecturas mientras no hay conexión para reenviarlas después.
- **Informes Técnicos en PDF:** Informe de un servidor o general de toda la infraestructura de las últimas 24 horas, 7 días o 30 días, con el diseño del panel (tipografías Inter y JetBrains Mono, tema claro). Incluye un diagnóstico con recomendaciones (un motor de reglas sobre los límites de cada servidor), disponibilidad y cortes en la recepción de datos, media, p95, máximo y tiempo por encima de los límites de cada métrica, gráficas vectoriales de CPU, RAM y latencia con la banda de lo normal, particiones de disco, las alertas del periodo (duración, resolución y tiempo medio de resolución) y los servicios vigilados con sus incidencias. El general ordena los servidores de peor a mejor y señala los que necesitan atención.
- **Históricos Optimizados:** Compatibilidad con *hypertables* y agregaciones continuas en TimescaleDB. Las gráficas piden a la base de datos medias por intervalo (15 min, 1 h, 24 h o 7 días) en lugar de descargar lecturas sueltas, y una tarea periódica borra los datos más antiguos que el periodo de retención configurado.
- **Registro de Auditoría:** Quién ha hecho qué, cuándo y desde qué IP: cambios de configuración con el valor anterior y el nuevo (reglas de alerta, servidores, servicios vigilados, comprobaciones HTTP, acciones remotas, usuarios, canales de aviso y SMTP), alertas reconocidas o resueltas, inicios de sesión (también los fallidos), cambios de contraseña e informes descargados. Solo lo consultan los administradores de la empresa, con filtros y exportación a CSV; no se puede modificar ni borrar desde la API y nunca guarda secretos (contraseñas, tokens ni webhooks).
- **Gestión Segura de Cuentas:** Recuperación de contraseña por correo, cambio de contraseña con cierre del resto de sesiones, límite de intentos de inicio de sesión, contraseñas SMTP cifradas en la base de datos y regeneración del token de un agente.

---

## 3. Arquitectura del Sistema y Stack Tecnológico

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, Uvicorn, PyJWT, Passlib/Bcrypt, fpdf2.
- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS, Lucide Icons, Recharts, Axios, next-themes.
- **Base de Datos:** PostgreSQL 15 con la extensión TimescaleDB para series temporales.
- **Agente de Telemetría:** Python 3.12, PyQt6, psutil, requests, PyInstaller.
- **Contenedores:** Docker y Docker Compose.

---

## 4. Estructura del Repositorio

```text
.
├── docker-compose.yml          # Orquestación de TimescaleDB, Backend y Frontend
├── .env.example                # Plantilla de configuración y secretos (copiar a .env)
├── backend/                    # API RESTful (FastAPI)
│   ├── app/
│   │   ├── api/                # Enrutadores (usuarios, servidores, métricas, alertas)
│   │   ├── core/               # Configuración centralizada y seguridad JWT
│   │   ├── crud/               # Operaciones de persistencia en base de datos
│   │   ├── db/                 # Sesión y configuración SQLAlchemy
│   │   ├── models/             # Modelos ORM (Empresa, Usuario, Servidor, Métrica, Alerta)
│   │   ├── schemas/            # Esquemas de validación Pydantic
│   │   ├── assets/fonts/       # Tipografías de los informes PDF (licencia OFL)
│   │   └── services/           # Motor de alertas, informes PDF y notificaciones
│   ├── alembic/                # Historial de migraciones de base de datos
│   ├── test/                   # Suite de pruebas (lógica, seguridad, integridad, carga)
│   ├── Dockerfile              # Imagen Docker del Backend
│   ├── docker-entrypoint.sh    # Aplica migraciones y arranca la API
│   ├── requirements.txt        # Dependencias de Python
│   └── requirements-dev.txt    # Dependencias de desarrollo y pruebas
├── frontend/                   # Interfaz de Usuario (Next.js)
│   ├── src/
│   │   ├── app/                # Rutas y páginas (Dashboard, Servidores, Alertas, Equipo, etc.)
│   │   ├── components/         # Componentes visuales reutilizables y gráficas
│   │   ├── hooks/              # Carga periódica de datos (useCarga)
│   │   └── services/           # Cliente HTTP, sesión, tipos y consumo de la API
│   ├── Dockerfile              # Imagen Docker del Frontend
│   └── package.json            # Dependencias de Node.js
├── agente/                     # Agente de monitorización
│   ├── agente.py               # Recolección, envío, bandeja del sistema y modo sin interfaz
│   ├── smi_agente/             # Fuentes de servicios (sistema, Docker, Kubernetes, HTTP) y acciones
│   ├── kubernetes/             # Permisos mínimos (RBAC) para informar de un clúster
│   ├── test/                   # Pruebas del agente (sin Docker ni Kubernetes reales)
│   ├── agente.spec             # Especificación para empaquetado con PyInstaller
│   ├── requirements.txt        # Dependencias del agente
│   └── README.md               # Instalación, systemd y arranque automático
└── .github/workflows/ci.yml    # Integración continua (pruebas, lint y compilación)
```

---

## 5. Requisitos Previos y Consideraciones Especiales

### Requisitos de Software
- **Docker** (versión 24.0 o superior) y **Docker Compose v2** (si se opta por despliegue en contenedores).
- **Node.js** (v20 o superior) y gestor de paquetes `npm` (para ejecución manual del frontend).
- **Python** (v3.11 o v3.12) y `pip` (para ejecución manual de backend y agente).

### Consideraciones Especiales
- **Permisos de Red e ICMP (Ping):** El agente recolector ejecuta una comprobación de latencia mediante comando `ping`. En ciertos entornos Linux protegidos puede requerirse que el usuario cuente con permisos para sockets raw (`setcap cap_net_raw+ep`). Si el ping falla, la latencia se envía vacía (no como 0 ms).
- **Librerías de Sistema para Compilación:** En sistemas basados en Debian/Ubuntu sin Docker, se requiere instalar dependencias para compilar `psycopg2`:
  ```bash
  sudo apt-get update && sudo apt-get install -y gcc libpq-dev
  ```
- **Soporte Gráfico para el Agente:** La interfaz de configuración del agente utiliza **PyQt6**. En un servidor sin entorno gráfico se usa `python agente.py --sin-interfaz`, que no necesita PyQt6 (ver [agente/README.md](agente/README.md)).

---

## 6. Instalación y Despliegue

### 6.1 Despliegue Rápido con Docker Compose (Recomendado)

La forma más rápida y reproducible de levantar todo el ecosistema (Base de datos + Backend + Frontend) es usando Docker Compose:

1. **Clonar el repositorio:**
   ```bash
   git clone https://github.com/ManuelBenLya/tfg.git
   cd tfg
   ```

2. **Configurar los secretos:** copia la plantilla y rellena `SECRET_KEY` y `MASTER_SECRET_KEY` con valores aleatorios (la API no arranca sin ellos):
   ```bash
   cp .env.example .env
   python -c "import secrets; print(secrets.token_hex(32))"   # ejecútalo una vez por cada secreto
   ```

3. **Levantar los servicios** (el backend aplica automáticamente las migraciones de Alembic al arrancar):
   ```bash
   docker compose up --build -d
   ```

4. **Verificar el estado de los contenedores:**
   ```bash
   docker compose ps
   ```

5. **Acceso a los servicios:**
   - **Frontend (Panel Web):** [http://localhost:3000](http://localhost:3000)
   - **Backend (API REST):** [http://localhost:8000](http://localhost:8000)
   - **Documentación Interactiva Swagger:** [http://localhost:8000/docs](http://localhost:8000/docs)
   - **Base de Datos TimescaleDB:** `localhost:5432`

---

### 6.2 Despliegue Manual / Entorno de Desarrollo Local

Si deseas ejecutar cada componente de forma individual para depuración o desarrollo:

#### a) Base de Datos
Inicia una instancia de TimescaleDB o PostgreSQL:
```bash
docker run -d --name db_timescale -p 5432:5432 \
  -e POSTGRES_USER=db_user \
  -e POSTGRES_PASSWORD=db_password \
  -e POSTGRES_DB=app_db \
  timescale/timescaledb:latest-pg15
```

#### b) Backend
1. Navega al directorio del backend:
   ```bash
   cd backend
   ```
2. Crea y activa un entorno virtual de Python:
   ```bash
   # En Windows
   python -m venv venv
   .\venv\Scripts\activate

   # En Linux / macOS
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Instala las dependencias:
   ```bash
   pip install --no-cache-dir -r requirements.txt
   ```
   Asegúrate de tener un `.env` (en la raíz del repositorio o en `backend/`) con `SECRET_KEY`, `MASTER_SECRET_KEY` y `DATABASE_URL`; puedes partir de `.env.example`.
4. Aplica las migraciones de base de datos con Alembic:
   ```bash
   alembic upgrade head
   ```
5. Inicia el servidor de desarrollo FastAPI:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

#### c) Frontend
1. Navega al directorio del frontend:
   ```bash
   cd ../frontend
   ```
2. Instala las dependencias de Node:
   ```bash
   npm install
   ```
3. Inicia el servidor de desarrollo de Next.js:
   ```bash
   npm run dev
   ```
4. Abre [http://localhost:3000](http://localhost:3000) en el navegador.

#### d) Agente Recolector
1. Navega al directorio del agente:
   ```bash
   cd ../agente
   ```
2. Instala las dependencias requeridas:
   ```bash
   pip install -r requirements.txt
   ```
3. Ejecuta el agente:
   ```bash
   python agente.py                                              # Con icono en la bandeja
   python agente.py --sin-interfaz --url <URL> --token <TOKEN>   # En servidores sin escritorio
   ```
   La instalación como servicio de systemd y el arranque automático están en [agente/README.md](agente/README.md).
   *(Opcional)* Para generar el archivo ejecutable binario:
   ```bash
   pyinstaller agente.spec
   ```
   El ejecutable resultante se encontrará en la carpeta `agente/dist/`.

---

## 7. Guía de Uso Rápido

### 7.1 Creación de Empresa y Primer Administrador
La plataforma funciona bajo un modelo multi-inquilino. Para inicializar una nueva organización:
1. Emite una petición HTTP `POST` a `/api/usuarios/crear-empresa-master` pasando en la cabecera `x-master-key` el valor de `MASTER_SECRET_KEY` que definiste en tu `.env`:
   ```bash
   curl -X POST "http://localhost:8000/api/usuarios/crear-empresa-master" \
     -H "Content-Type: application/json" \
     -H "x-master-key: <tu MASTER_SECRET_KEY>" \
     -d '{
       "nombre_empresa": "Mi Empresa IT",
       "email": "admin@empresa.com",
       "password": "PasswordSegura123!"
     }'
   ```
2. Accede al panel web en [http://localhost:3000/login](http://localhost:3000/login) e inicia sesión con las credenciales registradas.

### 7.2 Alta de Servidores y Token de Autenticación
1. Una vez dentro del panel, dirígete a la sección **Servidores** y haz clic en **Añadir Servidor**.
2. Indica el nombre del servidor (p. ej. `Servidor Producción 01`). La dirección IP es opcional: se detecta sola cuando el agente se conecta.
3. Copia la **URL de la API** y el **Token de Autenticación** que se muestran. *Nota: Por motivos de seguridad criptográfica, este token se presenta en claro una única vez al crearlo.* Si se pierde o se filtra, el botón de la llave del inventario genera uno nuevo e invalida el anterior, sin perder el histórico.

### 7.3 Conexión del Agente Recolector
1. Inicia el agente (`agente.py` o el binario compilado) en la máquina a monitorizar.
2. La primera vez se abre la ventana **Configuración del Agente** (después, desde el icono de la bandeja del sistema → **Configurar Agente**).
3. Introduce:
   - **URL de la API:** la que muestra el panel, p. ej. `http://<IP_DEL_BACKEND>:8000/api/metricas/`. Si pones solo el dominio, el agente completa la ruta.
   - **Token de Acceso:** pega el token generado en el paso anterior.
4. Guarda los cambios. El agente comenzará a enviar métricas cada 5 segundos y el servidor pasará a `Online` (pasa a `Offline` si deja de recibir métricas durante 30 segundos).

### 7.4 Cuadro de Mando y Telemetría
- En el **Panel principal**, visualiza métricas consolidadas en tiempo real: evolución de CPU, uso de memoria RAM (%), gráficas de latencia, desglose de particiones de disco y el estado de los servicios vigilados (primero los que fallan), de toda la infraestructura o de un servidor concreto, para los últimos 15 minutos, 1 hora, 24 horas o 7 días.
- La interfaz usa un estilo de consola oscuro por defecto, con un tema claro equivalente que se cambia desde la barra lateral.
- En **Servidores**, el botón del documento de cada fila descarga el informe PDF de ese servidor y «Informe general», el de todos los servidores que puede ver el usuario (todos los de la empresa para un administrador; los asignados para un técnico), en ambos casos eligiendo el periodo: 24 horas, 7 días o 30 días. La API: `GET /api/servidores/{id}/reporte-pdf?periodo=24h|7d|30d` y `GET /api/servidores/reporte-pdf?periodo=…`.
- En **Servidores**, el botón de la lista abre los servicios que ha informado el agente de ese servidor, en pestañas por origen (Sistema, Docker, Kubernetes, HTTP), con buscador y filtros por estado. Los administradores marcan ahí los que se vigilan (hasta 100 por servidor) y crean las comprobaciones HTTP (hasta 20); los técnicos pueden consultarlos.
- En **Servicios** se ven todos los vigilados con su detalle (réplicas, reinicios, código y latencia HTTP), filtrables por origen, estado y servidor. Si el agente lo permite, los administradores pueden reiniciarlos, pararlos o arrancarlos (con confirmación) y consultar el historial de acciones.
- Con un servidor elegido, las gráficas de CPU, RAM y latencia dibujan en verde la banda de lo normal para cada hora (umbrales dinámicos, cuando ya se ha aprendido) y en rojo discontinuo el límite crítico.
- En **Alertas** se ven las activas (primero las críticas) y el historial de resueltas, filtrables por gravedad, tipo (métricas, servicios, conexión) y servidor, con la etiqueta «anomalía» en las que se deben a un valor inusual para la hora, con el valor frente al límite, cuánto llevan o cuánto duraron, quién las ha reconocido y cómo se resolvieron. La barra lateral cuenta las activas y se pone en rojo si alguna es crítica.

### 7.5 Configuración de Alertas y Notificaciones
1. En **Servidores**, pulsa en **Reglas de alerta** para definir los límites de aviso y crítico (porcentaje de CPU, RAM y disco, y milisegundos de latencia), la duración que debe mantenerse un problema para alertar, si se avisa cuando el agente deja de enviar datos, los umbrales dinámicos (activarlos, la sensibilidad y lo aprendido para la hora actual) y el silencio de mantenimiento (1 h, 4 h o 24 h); y en **Servicios** para elegir los servicios vigilados.
2. En la sección **Ajustes**, configura las vías de notificación:
   - Servidor SMTP de tu empresa para alertas por correo electrónico (solo administradores; con botón para enviar un correo de prueba). La contraseña se guarda cifrada.
   - URLs de Webhooks de Discord o Slack para recibir avisos instantáneos en tus canales de equipo.

### 7.6 Cuentas y Contraseñas
- Cada usuario puede cambiar su contraseña en **Ajustes**; al hacerlo se cierran sus sesiones en otros dispositivos.
- En la pantalla de inicio de sesión, **¿Has olvidado tu contraseña?** envía un enlace válido 30 minutos (requiere SMTP configurado y la variable `FRONTEND_URL`).
- Un administrador puede asignar una contraseña temporal a un empleado desde **Mi Equipo**.
- Tras 5 intentos fallidos con el mismo correo (o 20 desde la misma IP) en 15 minutos, el inicio de sesión se bloquea temporalmente.

### 7.7 Registro de Auditoría
- Los administradores tienen en el menú **Auditoría** la lista de lo que ha pasado en su empresa, de lo más reciente a lo más antiguo: fecha, usuario e IP, acción, sobre qué (servidor, usuario o empresa) y el detalle, con el antes y el después de cada campo cambiado.
- Se filtra por categoría (configuración, alertas, accesos e informes), usuario, servidor (también uno ya borrado), fechas y texto libre, y **Exportar CSV** descarga lo filtrado (separado por `;` para abrirlo en Excel; la exportación también queda registrada).
- Qué se registra:
  - **Configuración:** alta de la empresa, altas, bajas, cambios de nombre y tokens de servidores, reglas de alerta, silencios, técnicos asignados, servicios vigilados, comprobaciones HTTP, acciones remotas, altas y bajas de usuarios, canales de aviso y SMTP de la empresa.
  - **Alertas:** las que se reconocen y las que se resuelven a mano.
  - **Accesos:** inicios de sesión y contraseñas incorrectas (solo de cuentas que existen; los intentos bloqueados no se registran), cambio, recuperación y restablecimiento de contraseñas.
  - **Informes:** cada PDF descargado, con el periodo.
- Los secretos se guardan como «(oculto)»: se sabe que cambiaron, no su valor. Al borrar un usuario o un servidor su historial se conserva; al borrar la empresa, se borra con ella.
- Los registros se conservan un año (`RETENCION_AUDITORIA_DIAS`). La API: `GET /api/auditoria/` (filtros `categoria`, `usuario`, `servidor_id`, `desde`, `hasta`, `q`; páginas con `limite` y `desplazamiento`) y `GET /api/auditoria/exportar`.

---

## 8. Variables de Entorno

La configuración se define en un archivo `.env` en la raíz del repositorio (lo usan tanto Docker Compose como el backend en local) o en `backend/`. Parte de la plantilla `.env.example`; el `.env` está en `.gitignore` y **nunca** debe subirse al repositorio.

| Variable | Descripción | Valor por Defecto |
| :--- | :--- | :--- |
| `SECRET_KEY` | Clave secreta para la firma de tokens JWT (mínimo 32 caracteres) | **Obligatoria**, sin valor por defecto |
| `MASTER_SECRET_KEY` | Clave maestra para el aprovisionamiento de empresas SaaS (mínimo 16 caracteres) | **Obligatoria**, sin valor por defecto |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Credenciales de la base de datos en Docker Compose | `db_user` / `db_password` / `app_db` |
| `DATABASE_URL` | Cadena de conexión para el backend fuera de Docker (en Docker se construye a partir de `POSTGRES_*`) | `postgresql://db_user:db_password@localhost:5432/app_db` |
| `ALGORITHM` | Algoritmo de firma de tokens | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Tiempo de validez del token de sesión | `30` |
| `RESET_TOKEN_EXPIRE_MINUTES` | Validez del enlace de recuperación de contraseña | `30` |
| `FRONTEND_URL` | URL pública del panel, usada en el enlace de recuperación de contraseña | `http://localhost:3000` |
| `CORS_ORIGINS` | Orígenes permitidos, separados por comas (en producción, la URL del panel) | `*` |
| `LOGIN_MAX_INTENTOS` / `LOGIN_MAX_INTENTOS_IP` / `LOGIN_VENTANA_MINUTOS` | Límite de intentos de inicio de sesión fallidos por correo y por IP | `5` / `20` / `15` |
| `RETENCION_METRICAS_DIAS` / `RETENCION_ALERTAS_DIAS` | Días que se conservan las métricas y las alertas resueltas (`0` = siempre) | `30` / `90` |
| `RETENCION_AUDITORIA_DIAS` | Días que se conserva el registro de auditoría (`0` = siempre) | `365` |
| `MANTENIMIENTO_AUTOMATICO` / `MANTENIMIENTO_INTERVALO_HORAS` | Tareas periódicas: limpieza de datos antiguos (cada N horas), alerta de agentes desconectados (cada minuto) y recálculo de las líneas base de los umbrales dinámicos (cada hora) | `true` / `6` |
| `SEGUNDOS_PARA_OFFLINE` | Segundos sin métricas para considerar un servidor `Offline` | `30` |
| `FORWARDED_ALLOW_IPS` | Proxies de los que se acepta `X-Forwarded-For` (IP real del agente) | `*` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | SMTP global para alertas (cada empresa puede configurar el suyo) | `smtp.gmail.com` / `587` / vacío / vacío / vacío (= `SMTP_USER`) |
| `NEXT_PUBLIC_API_URL` | URL de la API accesible desde el frontend (se incrusta al compilar) | `http://localhost:8000` |

---

## 9. Pruebas e Integración Continua

El proyecto incluye pruebas automatizadas con **Pytest** que atacan la API real (FastAPI `TestClient` sobre SQLite en memoria, sin necesidad de PostgreSQL) y pruebas de rendimiento con **Locust**:

- `test/integridad/`: aislamiento multi-tenant (una empresa no puede leer ni modificar recursos de otra).
- `test/logica/`: motor de alertas (problemas sostenidos frente a picos sueltos, aviso y crítico, subida de gravedad, resolución automática con histéresis, una sola activa por problema, reconocer y resolver a mano, silencio, desconexión del agente, notificaciones agrupadas, RAM en %), umbrales dinámicos (franjas con zona horaria, percentiles, aprendizaje, franjas irregulares como el caso 5 %/90 %, mínimo absoluto, sensibilidad, anomalía que sube a crítico y banda en las gráficas), servicios vigilados (orígenes, estado degradado, alertas al fallar, detenerse o desaparecer y su resolución, reinicios en bucle, compatibilidad con agentes antiguos, permisos y aislamiento), comprobaciones HTTP, acciones remotas (permisos, entrega única, caducidad, resultado solo del propio agente), informes PDF (media, p95 y tiempo sobre los límites, disponibilidad con cortes, alertas que se solapan con el periodo, incidencias de servicios, discos, reglas del diagnóstico, periodos, nombres con emojis, informe general por rol y texto de los PDF leído con pypdf), registro de auditoría (qué se registra con su antes y después, IP, inicios de sesión fallidos sin llenar la tabla, que nunca se guardan secretos, solo administradores y de su empresa, sin modificar ni borrar, filtros, páginas, CSV con fórmulas neutralizadas y retención), series agregadas, retención de datos, estado Online/Offline y regeneración de tokens.
- `test/seguridad/`: hash de contraseñas y tokens, roles (RBAC), validación de entradas, datos que no deben exponerse, configuración obligatoria de secretos, límite de intentos de login, cambio y recuperación de contraseña y cifrado del SMTP.

En cada `push` y *pull request*, GitHub Actions (`.github/workflows/ci.yml`) ejecuta las pruebas del backend y las del agente (lectura de Docker y Kubernetes con datos de ejemplo, comprobaciones HTTP y acciones) con Python 3.12, y comprueba el frontend con ESLint, TypeScript y la compilación de producción.

```bash
cd backend

# Instalar dependencias de desarrollo (incluye pytest)
pip install -r requirements-dev.txt

# Ejecución de toda la batería de pruebas
pytest -v

# Pruebas de carga con Locust (pip install locust); los tokens se pasan por variable de entorno
SMI_AGENT_TOKENS="<token1>,<token2>" locust -f test/carga/locustfile.py --host=http://localhost:8000
```

---

## 10. Autor

- **Manuel Benítez Lyashenko**
- **María Luque Ródriguez**
- **Antonio Araúzo Azofra**
- Trabajo Fin de Grado — *Grado en Ingeniería Informática (Mención en Ingeniería del Software)*
- Escuela Politécnica Superior de Córdoba (**EPSC**), Universidad de Córdoba (**UCO**)
