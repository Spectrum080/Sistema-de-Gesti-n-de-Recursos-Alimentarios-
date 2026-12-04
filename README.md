<div align="center">

# Sistema de Gestión de Recursos Alimentarios (Hambre Cero)

<p align="center">
  <strong>Plataforma web desarrollada en Python y Django orientada a mitigar el desperdicio de alimentos en comercios y restaurantes, optimizando la gestión de inventarios, alertas de caducidad, métricas KPI, comprobantes PDF oficiales, libros de Excel estructurados para base de datos y la canalización de excedentes hacia organizaciones receptoras antes de su vencimiento.</strong>
</p>

<!-- Badges de Tecnologías principales -->
<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Django-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django" />
  <img src="https://img.shields.io/badge/HTML5%20%26%20CSS3-E34F26?style=for-the-badge&logo=html5&logoColor=white" alt="HTML5 y CSS3" />
  <img src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/xhtml2pdf%20%26%20openpyxl-111111?style=for-the-badge&logo=microsoftexcel&logoColor=white" alt="xhtml2pdf y openpyxl" />
</p>

</div>

---

## Descripción Académica

Proyecto Integrador desarrollado en la **Universidad del Valle de México (UVM)** — **Campus Reforma**, para la carrera de **Ingeniería en Sistemas Computacionales**, tercer semestre, en la materia de **Programación Orientada a Objetos**, impartida por el profesor **César Antonio Ríos Olivares**.

---

## Arquitectura y Principios de POO Aplicados

El sistema aplica **Herencia**, **Encapsulamiento** y **Polimorfismo** en el backend de Django, los generadores de documentos y las plantillas HTML:

- **Herencia de Modelos (`users/models.py`)**:
  - `Usuario` hereda de `AbstractUser` y añade `telefono`, `direccion` y métodos encapsulados de consulta (`obtener_mis_donaciones`, `obtener_donaciones_para_receptor`, `obtener_mi_historial_receptor`).
  - `Donante(Usuario)` extiende `Usuario` con `nombre_local` y `tipo`.
  - `Receptor(Usuario)` extiende `Usuario` con `nombre_org` y `capacidad`.
  - `Administrador(Usuario)` extiende `Usuario` para supervisión general.
- **Herencia en Exportación de Reportes (`users/pdf_utils.py` y `users/excel_utils.py`)**:
  - `GeneradorPDFBase` → `ReciboPDFDonante` / `InformePDFReceptor`: motor HTML/CSS → PDF (`xhtml2pdf`) en paleta formal negro/gris con marca de agua diagonal, firmas manuscritas, sello oficial y código QR ampliado que redirige a la descarga del PDF.
  - `GeneradorExcelBase` → `ExcelDonante` / `ExcelReceptor`: motor `openpyxl` en escala ejecutiva negro/blanco/gris con 3 hojas estructuradas (`Resumen_Ejecutivo` con fórmulas dinámicas, `Base_Datos_Donaciones` de 27 columnas con AutoFilter y `Diccionario_Datos`).
- **Herencia de Plantillas HTML**:
  - Todas las vistas autenticadas (`dashboardDonante`, `dashboardReceptor`, `dashboardKpisDonante`, `dashboardKpisReceptor`, `perfil`, `configuracion`, `cargarDonaciones`, `consultarDonaciones`, `historialDonaciones`, `mis_notificaciones`, `responderDonacion`) heredan de `users/dashboard.html`.
  - Las vistas de acceso (`Sing_up`, `reset_password`, `reset_done`, `reset_confirm`, `reset_complete`) heredan de `users/login.html`.
  - Los reportes PDF heredan de `users/pdf/base_pdf.html`.
  - Los modales de decisión y comentarios se reutilizan mediante parciales (`_modal_estado_donacion.html` y `_modal_comentarios_donacion.html`).
- **Encapsulamiento y Privacidad por Rol**:
  - **Donante**: solo visualiza y consulta sus propias donaciones (`Mis Donaciones`, detalle, reportes y KPIs propios).
  - **Receptor**: en **Aceptar Donaciones** atiende entregas pendientes; su **Historial de Donaciones**, reportes y **KPIs de Recepción** son estrictamente privados por organización.

---

## Funcionalidades Implementadas

### 1. Autenticación, Validaciones y Seguridad
- Registro de usuarios en `/users/signup/` (con redirección compatible desde `/users/Sing_up/`) eligiendo rol (**Donante** o **Receptor**), inicio de sesión, recuperación de contraseña y cierre de sesión seguro (`POST /users/logout/`).
- **Validaciones estrictas (`users/validators.py` y `alertas/views.py`)**:
  - Correo electrónico con validación sintáctica y detección de dominios con errores tipográficos (`gmai.com`, `hotmial.com`, etc.).
  - Validación de formato y longitud para teléfono (10–15 dígitos), razón social/organización y dirección, más sanitización de etiquetas HTML.
  - Bloqueo obligatorio de perfil incompleto antes de publicar o gestionar donaciones.
  - **Evidencia fotográfica segura**: validación estricta en backend de extensión, tipo MIME (`image/jpeg`, `image/png`, `image/webp`), integridad real con `Pillow` y límite máximo de **5 MB**, almacenada únicamente en `MEDIA_URL` (sin duplicar Base64 en SQLite).

### 2. Flujo del Donante
- **Panel Donante** (`/users/dashboardDonante/`): métricas privadas, exportación de informes en **PDF oficial** y **Excel (`.xlsx`)**, y guía interactiva *"¿Cómo donar en 4 simples pasos?"* adaptada a Modo Claro y Modo Oscuro.
- **KPIs de Donaciones** (`/users/kpis/donante/` + `/users/api/kpis/donante/`): gráficas interactivas por categoría, estado, urgencia y aprovechamiento.
- **Formulario de Nueva Donación** (`/alertas/cargarDonaciones/`):
  - Reglas sanitarias estrictas: bloquea alimentos con fecha de caducidad pasada (`fecha_caducidad >= hoy`), cantidades `<= 0` y rangos horarios invertidos (`hora_desde < hora_hasta`).
  - Categorías unificadas con *Mis Donaciones* e *Historial*, unidades en siglas (`kg`, `L`, `pzas`, `porc`, `cajas`), conservación, evidencia fotográfica validada y declaración obligatoria de higiene.

### 3. Flujo del Receptor
- **Panel Receptor** (`/users/dashboardReceptor/`): métricas del acopio pendiente, exportación PDF/Excel y guía interactiva de 4 pasos.
- **Aceptar Donaciones** (`/alertas/consultarDonaciones/?rol=receptor`): bandeja de entregas disponibles con filtro unificado de categorías, paginación, evidencia y modal de decisión (**Aceptar**, **Reservar**, **Rechazar** o **Quitar**).
- **Historial de Donaciones** (`/alertas/historialDonaciones/?rol=receptor`): corrección de decisiones desde la misma mini ventana modal y opción **Regresar a Consultar Donaciones** para devolver entregas al estado disponible (`Recibido`).
- **KPIs de Recepción** (`/users/kpis/receptor/` + `/users/api/kpis/receptor/`): análisis interactivo de volumen canalizado, categorías, cadena de frío, raciones atendidas y urgencia por caducidad.

### 4. Exportación Formal en PDF (Negro/Gris + QR de Descarga) y Excel (`.xlsx`)
- Selector de periodo en el modal **Exportar Informe**: **Todas las donaciones**, **Última semana (7 días)** y **Último día (24 hrs)**.
- **Documento PDF (`.pdf`)**: diseño ejecutivo sobrio en escala negro/gris con marca de agua diagonal **HAMBRE CERO**, sello circular, firmas manuscritas imaginarias (institucional y del receptor) y **código QR ampliado que redirige directamente a la descarga del mismo PDF**.
- **Libro de Excel (`.xlsx`)**: diseño monocromático formal (negro, blanco y grises) con **3 hojas** listas para administración de base de datos:
  1. `Resumen_Ejecutivo` (metadatos y KPIs con fórmulas dinámicas `COUNTA`, `SUM`, `AVERAGE`, `COUNTIF`, `SUMIF`).
  2. `Base_Datos_Donaciones` (tabla normalizada de **27 columnas** con cabecera fija y **AutoFilter**).
  3. `Diccionario_Datos` (tipos SQL/BD, nulabilidad y descripción de cada campo).

### 5. Interfaz, Notificaciones y Accesibilidad
- **Sidebar colapsable y fijo al hacer scroll** (`position: sticky`) con branding oficial de **Hambre Cero**, modal de **Documentación** en 2 pestañas (**Manual de Usuario** + **Documentación Técnica** sincronizada con `README.md`) y modal de **Créditos**.
- **Campanita global de notificaciones** con alertas automáticas de **Alto Riesgo** (`<= 3 días` para vencer) y centro `/alertas/mis-notificaciones/` con marcado individual y masivo filtrado estrictamente por `rol_destino`.
- **Accesibilidad persistida en sesión**: Modo Oscuro completo, Alto Contraste, escala global de fuente (`100%`, `108%`, `115%`) y alertas de caducidad inmediata.

---

## Estructura del Proyecto

```text
Sistema-de-Gesti-n-de-Recursos-Alimentarios--main/
├── manage.py
├── db.sqlite3
├── README.md
├── proyectocomida/
│   ├── settings.py              # Configuración Django, AUTH_USER_MODEL, DEFAULT_AUTO_FIELD, MEDIA y context processors
│   └── urls.py                  # Enrutamiento raíz y servicio de archivos media en DEBUG
├── core/                        # Aplicación base compartida
├── users/
│   ├── models.py                # Usuario, Donante, Receptor, Administrador y métodos encapsulados
│   ├── validators.py            # Validación y sanitización estricta de correos, perfil, fechas y horarios
│   ├── pdf_utils.py             # Generación HTML/CSS -> PDF en negro/gris con marca de agua, firmas, sello y QR
│   ├── excel_utils.py           # Generación formal de libros Excel (.xlsx) con 3 hojas y 27 columnas BD
│   ├── views.py                 # Dashboards, KPIs/APIs, perfil, configuración, registro y exportación PDF/Excel/CSV
│   ├── urls.py                  # Rutas de autenticación, paneles, KPIs, perfil y reportes
│   ├── static/users/            # CSS modular (styles.css) e imágenes (logo_hambre_cero.png, ImgRecurso.jpg)
│   └── templates/users/         # dashboard, dashboardDonante, dashboardReceptor, dashboardKpis*, perfil, login, pdf/*
└── alertas/
    ├── models.py                # Alimento, Donacion, MovimientoInventario, Alerta, Notificacion
    ├── views.py                 # cargarDonaciones (validación imagen 5 MB), consultarDonaciones, historialDonaciones, detalle, notificaciones
    ├── context_processors.py    # Inyección global de notificaciones por rol, rol activo y documentación README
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
| `/users/exportar-informe/` | Descarga de reporte en PDF oficial (`.pdf`), Excel (`.xlsx`) o CSV | Autenticado |
| `/alertas/cargarDonaciones/` | Formulario validado para publicar donaciones | Donante |
| `/alertas/consultarDonaciones/` | Mis Donaciones (Donante) / Aceptar Donaciones (Receptor) | Autenticado |
| `/alertas/historialDonaciones/` | Historial privado con corrección y devolución | Receptor |
| `/alertas/donacion/<id>/` | Detalle completo de una donación | Autenticado (encapsulado) |
| `/alertas/mis-notificaciones/` | Centro de notificaciones y lectura por rol | Autenticado |

---

## Tecnologías Utilizadas

| Categoría | Tecnología |
| :--- | :--- |
| **Lenguaje Core** | `Python 3.x` |
| **Framework Web** | `Django 5.x` |
| **Frontend** | `HTML5`, `CSS3` (Flexbox, CSS Grid, variables `:root`) |
| **Base de Datos** | `SQLite3` |
| **Reportes y Documentación** | `xhtml2pdf`, `openpyxl`, `Pillow`, `qrcode`, `Markdown` |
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
pip install django pillow xhtml2pdf openpyxl qrcode markdown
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
