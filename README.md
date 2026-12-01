<div align="center">

# Sistema de Gestión de Recursos Alimentarios (Hambre Cero)

<p align="center">
  <strong>Plataforma web desarrollada en Python y Django orientada a mitigar el desperdicio de alimentos en comercios y restaurantes, optimizando la gestión de inventarios, alertas de caducidad, métricas KPI, comprobantes PDF oficiales y la canalización de excedentes hacia organizaciones receptoras antes de su vencimiento.</strong>
</p>

<!-- Badges de Tecnologías principales -->
<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Django-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django" />
  <img src="https://img.shields.io/badge/HTML5%20%26%20CSS3-E34F26?style=for-the-badge&logo=html5&logoColor=white" alt="HTML5 y CSS3" />
  <img src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/xhtml2pdf-4A5CE8?style=for-the-badge&logo=adobeacrobatreader&logoColor=white" alt="xhtml2pdf" />
</p>

</div>

---

## Descripción Académica

Proyecto Integrador desarrollado en la **Universidad del Valle de México (UVM)** — **Campus Reforma**, para la carrera de **Ingeniería en Sistemas Computacionales**, tercer semestre, en la materia de **Programación Orientada a Objetos**, impartida por el profesor **César Antonio Ríos Olivares**.

---

## Arquitectura y Principios de POO Aplicados

El sistema aplica **Herencia**, **Encapsulamiento** y **Polimorfismo** tanto en el backend de Django como en las plantillas HTML y generación de documentos:

- **Herencia de Modelos (`users/models.py`)**:
  - `Usuario` hereda de `AbstractUser` y añade `telefono`, `direccion` y métodos encapsulados de consulta (`obtener_mis_donaciones`, `obtener_donaciones_para_receptor`, `obtener_mi_historial_receptor`).
  - `Donante(Usuario)` extiende `Usuario` con `nombre_local` y `tipo`.
  - `Receptor(Usuario)` extiende `Usuario` con `nombre_org` y `capacidad`.
  - `Administrador(Usuario)` extiende `Usuario` para supervisión general.
- **Herencia en Generación de Reportes PDF (`users/pdf_utils.py`)**:
  - `GeneradorPDFBase` centraliza el renderizado HTML/CSS → PDF (`xhtml2pdf`), la marca de agua institucional, sello oficial, logotipo y código QR.
  - `ReciboPDFDonante` e `InformePDFReceptor` heredan de `GeneradorPDFBase` y especializan los indicadores, tablas y firmas según el rol.
- **Herencia de Plantillas HTML**:
  - Todas las vistas autenticadas (`dashboardDonante`, `dashboardReceptor`, `dashboardKpisDonante`, `dashboardKpisReceptor`, `perfil`, `configuracion`, `cargarDonaciones`, `consultarDonaciones`, `historialDonaciones`, `mis_notificaciones` y `responderDonacion`) heredan de `users/dashboard.html`.
  - Las vistas de acceso (`Sing_up`, `reset_password`, `reset_done`, `reset_confirm`, `reset_complete`) heredan de `users/login.html`.
  - Los reportes PDF heredan de `users/pdf/base_pdf.html`.
  - Los modales de decisión y comentarios se reutilizan mediante parciales (`_modal_estado_donacion.html` y `_modal_comentarios_donacion.html`).
- **Encapsulamiento y Privacidad por Rol**:
  - **Donante**: solo visualiza y consulta sus propias donaciones (`Mis Donaciones`, detalle y KPIs propios).
  - **Receptor**: en **Aceptar Donaciones** visualiza las entregas pendientes por atender, mientras que su **Historial de Donaciones** y sus **KPIs de Recepción** son estrictamente privados por organización.

---

## Funcionalidades Implementadas

### 1. Autenticación, Validaciones y Menú de Cuenta
- Registro de usuarios en `/users/signup/` (con redirección compatible desde `/users/Sing_up/`) eligiendo rol (**Donante** o **Receptor**), alternancia visible para mostrar/ocultar contraseña y cierre de sesión seguro (`POST /users/logout/`).
- **Validaciones estrictas (`users/validators.py`)**:
  - Correo electrónico con verificación sintáctica y detección de dominios con errores tipográficos comunes (`gmai.com`, `hotmial.com`, etc.).
  - Validación de formato y longitud para teléfono, razón social/organización y dirección, más sanitización de etiquetas HTML.
  - Recuperación de contraseña configurada con `EMAIL_BACKEND` estándar de Django.
- Menú desplegable de cuenta con acceso a **Mi Perfil**, **Configuración**, **Soporte Técnico** (modal) y **Cerrar Sesión**.

### 2. Flujo del Donante
- **Panel Donante** (`/users/dashboardDonante/`): métricas privadas (total de donaciones, peso acumulado en KG, estatus), exportación de informes en **PDF oficial** y **CSV**, y guía visual *"¿Cómo donar en 4 simples pasos?"*.
- **KPIs de Donaciones** (`/users/kpis/donante/` + `/users/api/kpis/donante/`): gráficas interactivas por categoría, estado, urgencia y aprovechamiento con filtros dinámicos.
- **Formulario de Nueva Donación** (`/alertas/cargarDonaciones/`):
  - Prellenado automático y verificación de perfil completo y válido.
  - Reglas de negocio sanitarias: bloquea alimentos con fecha de caducidad pasada (`fecha_caducidad >= hoy`) y rangos horarios invertidos (`hora_desde < hora_hasta`).
  - Clasificación, conservación, evidencia fotográfica y declaración obligatoria de higiene.
- **Mis Donaciones** (`/alertas/consultarDonaciones/?rol=donante`): tabla paginada, filtro por categoría, vista de detalle (`/alertas/donacion/<id>/`) y lectura de comentarios del receptor.

### 3. Flujo del Receptor
- **Panel Receptor** (`/users/dashboardReceptor/`): métricas del acopio pendiente, exportación de informe de gestión en PDF/CSV y guía visual *"¿Cómo recibir donaciones en 4 simples pasos?"*.
- **Aceptar Donaciones** (`/alertas/consultarDonaciones/?rol=receptor`): bandeja de entregas disponibles con filtro, paginación, evidencia y modal de decisión (**Aceptar**, **Reservar**, **Rechazar** o **Quitar**).
- **Historial de Donaciones** (`/alertas/historialDonaciones/?rol=receptor`):
  - Corrección de decisiones desde la misma mini ventana modal actualizando estado y notificando al donante.
  - Opción **Regresar a Consultar Donaciones** para devolver entregas al estado disponible (`Recibido`) en caso de equivocación.
- **KPIs de Recepción** (`/users/kpis/receptor/` + `/users/api/kpis/receptor/`): análisis interactivo de volumen canalizado, categorías, cadena de frío, raciones atendidas y urgencia por caducidad.

### 4. Exportación Oficial en PDF (HTML/CSS → PDF) y CSV
- Selector de periodo en el modal de exportación: **Todas las donaciones**, **Última semana (7 días)** y **Último día (24 hrs)**.
- **Recibo Oficial de Donación (Donante)**: membrete institucional, carta de agradecimiento, ficha del donante, tarjetas KPI, tabla de desglose, **marca de agua diagonal HAMBRE CERO**, sello circular, firma institucional y **código QR de verificación**.
- **Informe y Recibo de Gestión (Receptor)**: datos de la organización, 4 KPIs de impacto, desglose con donante y peso, lista de verificación sanitaria, **doble bloque de firmas** (Receptor + HAMBRE CERO), marca de agua, sello y código QR.

### 5. Interfaz Moderna, Notificaciones y Accesibilidad
- **Sidebar colapsable** (`☰`) con branding limpio de **Hambre Cero**, navegación adaptada por rol y visor integrado de **Documentación (`README.md`)** en ventana modal.
- **Campanita global de notificaciones** (`alertas.context_processors.notificaciones_globales`) con alertas automáticas de **Alto Riesgo** para alimentos próximos a caducar (`<= 3 días`) y centro completo en `/alertas/mis-notificaciones/`.
- **Accesibilidad persistida en sesión**: Modo Oscuro, Alto Contraste, escala global de fuente (`100%`, `108%`, `115%`) y alertas de caducidad inmediata.

---

## Estructura del Proyecto

```text
Sistema-de-Gesti-n-de-Recursos-Alimentarios--main/
├── manage.py
├── db.sqlite3
├── README.md
├── proyectocomida/
│   ├── settings.py              # Configuración Django, AUTH_USER_MODEL, EMAIL_BACKEND, MEDIA y context processors
│   └── urls.py                  # Enrutamiento raíz y archivos media en DEBUG
├── core/                        # Aplicación base compartida
├── users/
│   ├── models.py                # Usuario, Donante, Receptor, Administrador y métodos encapsulados
│   ├── validators.py            # Validación y sanitización estricta de correos, perfil, fechas y horarios
│   ├── pdf_utils.py             # Generación HTML/CSS -> PDF con marca de agua, firmas, sello y QR
│   ├── views.py                 # Dashboards, KPIs/APIs, perfil, configuración, registro y exportación
│   ├── urls.py                  # Rutas de autenticación, paneles, KPIs, perfil y reportes
│   ├── static/users/            # CSS modular (styles.css) e imágenes (logo_hambre_cero.png, logo.jpg)
│   └── templates/users/         # dashboard, dashboardDonante, dashboardReceptor, dashboardKpis*, perfil, pdf/*
└── alertas/
    ├── models.py                # Alimento, Donacion, MovimientoInventario, Alerta, Notificacion
    ├── views.py                 # cargarDonaciones, consultarDonaciones, historialDonaciones, detalle, notificaciones
    ├── context_processors.py    # Inyección global de notificaciones por rol y documentación README
    ├── utils/notificaciones.py  # Generación de notificaciones y alertas de alto riesgo
    ├── migrations/              # Migraciones 0001 a 0004
    └── templates/alertas/       # Plantillas de donaciones, notificaciones y modales parciales _modal_*
```

---

## Mapa de Rutas Principales

| Ruta | Descripción | Rol |
| :--- | :--- | :--- |
| `/users/login/` | Inicio de sesión | Público |
| `/users/signup/` | Registro de cuenta (Donante / Receptor) | Público |
| `/users/logout/` | Cierre de sesión (`POST`) | Autenticado |
| `/users/dashboardDonante/` | Panel principal del Donante | Donante |
| `/users/dashboardReceptor/` | Panel principal del Receptor | Receptor |
| `/users/kpis/donante/` | Panel interactivo de KPIs de Donaciones | Donante |
| `/users/kpis/receptor/` | Panel interactivo de KPIs de Recepción | Receptor |
| `/users/mi-perfil/` | Consulta y edición validada del perfil | Autenticado |
| `/users/configuracion/` | Modo oscuro, alto contraste, fuente y alertas | Autenticado |
| `/users/exportar-informe/` | Descarga de reporte en PDF oficial o CSV | Autenticado |
| `/alertas/cargarDonaciones/` | Formulario validado para publicar donaciones | Donante |
| `/alertas/consultarDonaciones/` | Mis Donaciones (Donante) / Aceptar Donaciones (Receptor) | Autenticado |
| `/alertas/historialDonaciones/` | Historial privado con corrección y devolución | Receptor |
| `/alertas/donacion/<id>/` | Detalle completo de una donación | Autenticado (encapsulado) |
| `/alertas/mis-notificaciones/` | Centro de notificaciones y lectura | Autenticado |

---

## Tecnologías Utilizadas

| Categoría | Tecnología |
| :--- | :--- |
| **Lenguaje Core** | `Python 3.x` |
| **Framework Web** | `Django 5.x` |
| **Frontend** | `HTML5`, `CSS3` (Flexbox, CSS Grid, variables `:root`) y `Vanilla JS` mínimo |
| **Base de Datos** | `SQLite3` |
| **Reportes y Documentación** | `xhtml2pdf`, `Pillow`, `qrcode`, `Markdown` |
| **Control de Versiones** | `Git` & `GitHub` |

---

## Instalación y Ejecución

### 1. Clonar el repositorio
```bash
git clone https://github.com/Spectrum080/Sistema-de-Gesti-n-de-Recursos-Alimentarios-.git
cd Sistema-de-Gesti-n-de-Recursos-Alimentarios-
```

### 2. Instalar dependencias
```bash
pip install django pillow xhtml2pdf qrcode markdown
```

### 3. Aplicar migraciones
```bash
python manage.py migrate
```

### 4. Ejecutar el servidor local
```bash
python manage.py runserver
```
Abre en tu navegador: `http://127.0.0.1:8000/users/login/`

---

## Equipo de Desarrollo

Proyecto desarrollado en equipo por estudiantes de Ingeniería en Sistemas Computacionales:

- **Santiago Antonio Rodriguez Chua**
- **Gutierrez Cardenas Carlos Jose**
- **Christian Arturo Hernandez Bustamante**
- **Maximiliano Nuñez Rojas**
- **Osvaldo Arath Vazquez Islas**
- **Seth Carlos Esparragoza Morales**
