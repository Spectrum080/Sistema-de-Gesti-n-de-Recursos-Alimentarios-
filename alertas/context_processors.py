import os
import re

import markdown
from django.conf import settings
from django.utils.safestring import mark_safe

# Importa el modelo Notificacion para consultar las alertas pendientes del usuario
from alertas.models import Notificacion
# Importa la función que genera alertas de alto riesgo por caducidad sin duplicarlas
from alertas.utils.notificaciones import sincronizar_alertas_alto_riesgo

# Caché ligero en memoria para el HTML del README (solo se regenera si cambia el archivo)
_README_CACHE = {'mtime': None, 'html': ''}


def _obtener_documentacion_readme_html():
    """Lee README.md, lo convierte a HTML seguro y lo almacena en caché por fecha de modificación."""
    ruta_readme = os.path.join(settings.BASE_DIR, 'README.md')
    if not os.path.exists(ruta_readme):
        return mark_safe('<p>No se encontró el archivo README.md en el proyecto.</p>')

    try:
        mtime = os.path.getmtime(ruta_readme)
    except OSError:
        mtime = None

    if _README_CACHE['mtime'] == mtime and _README_CACHE['html']:
        return _README_CACHE['html']

    try:
        with open(ruta_readme, 'r', encoding='utf-8') as f:
            contenido_md = f.read()
    except OSError:
        return mark_safe('<p>No fue posible leer la documentación en este momento.</p>')

    # Elimina bloques HTML crudos potencialmente inseguros (script/iframe) antes de renderizar
    contenido_limpio = re.sub(
        r'<(script|iframe|object|embed)\b[^>]*>.*?</\1>',
        '',
        contenido_md,
        flags=re.IGNORECASE | re.DOTALL,
    )
    html_renderizado = markdown.markdown(
        contenido_limpio,
        extensions=['tables', 'fenced_code', 'nl2br'],
    )
    html_seguro = mark_safe(html_renderizado)
    _README_CACHE['mtime'] = mtime
    _README_CACHE['html'] = html_seguro
    return html_seguro


def notificaciones_globales(request):
    """
    Context processor que inyecta en todas las plantillas que heredan de dashboard.html:
    - notificaciones_pendientes: lista de notificaciones no leídas del usuario actual.
    - total_no_leidas: total numérico de notificaciones sin leer.
    - cantidad_notis_pendientes: alias usado por el indicador rojo de la campanita.
    - documentacion_readme_html: contenido HTML actualizado de README.md para el modal de Documentación.
    """
    # Si el usuario no ha iniciado sesión, retorna valores vacíos seguros
    if not request.user.is_authenticated:
        return {
            'notificaciones_pendientes': [],
            'total_no_leidas': 0,
            'cantidad_notis_pendientes': 0,
            'documentacion_readme_html': '',
            'mostrar_menu_receptor': False,
            'rol_etiqueta': 'Invitado',
        }

    # Si las alertas de caducidad están activas en sesión, sincroniza avisos de alto riesgo
    if request.session.get('notif_caducidad', True):
        sincronizar_alertas_alto_riesgo(request.user)

    # Consulta base: solo notificaciones no leídas dirigidas al usuario en sesión
    pendientes_qs = Notificacion.objects.filter(
        destiny=request.user,
        read=False,
    )

    # Filtra por rol real de la cuenta (incluyendo avisos 'general') para evitar fugas entre roles
    if hasattr(request.user, 'donante'):
        pendientes_qs = pendientes_qs.filter(rol_destino__in=['donante', 'general'])
    elif hasattr(request.user, 'receptor'):
        pendientes_qs = pendientes_qs.filter(rol_destino__in=['receptor', 'general'])
    else:
        # Si es administrador, permite filtrar según la ruta visitada
        path = request.path.lower()
        if 'donante' in path:
            pendientes_qs = pendientes_qs.filter(rol_destino__in=['donante', 'general'])
        elif 'receptor' in path:
            pendientes_qs = pendientes_qs.filter(rol_destino__in=['receptor', 'general'])

    # Calcula una sola vez la cantidad de notificaciones sin leer
    total = pendientes_qs.count()

    # Determina en Python el rol activo para evitar condiciones largas en plantillas HTML
    url_name = getattr(getattr(request, 'resolver_match', None), 'url_name', '') or ''
    rol_param = request.GET.get('rol', '')
    es_cuenta_receptor = hasattr(request.user, 'receptor')
    es_cuenta_donante = hasattr(request.user, 'donante')
    if es_cuenta_receptor:
        mostrar_menu_receptor = True
    elif es_cuenta_donante:
        mostrar_menu_receptor = False
    else:
        mostrar_menu_receptor = (
            rol_param == 'receptor'
            or url_name == 'dashboardReceptor'
            or (
                request.session.get('rol_activo') == 'receptor'
                and rol_param != 'donante'
                and url_name != 'dashboardDonante'
            )
        )
    if es_cuenta_donante:
        rol_etiqueta = 'Donante'
    elif es_cuenta_receptor:
        rol_etiqueta = 'Receptor'
    else:
        rol_etiqueta = 'Administrador'

    # Retorna las variables globales disponibles en cualquier plantilla del proyecto
    return {
        'notificaciones_pendientes': pendientes_qs,
        'total_no_leidas': total,
        'cantidad_notis_pendientes': total,
        'documentacion_readme_html': _obtener_documentacion_readme_html(),
        'mostrar_menu_receptor': mostrar_menu_receptor,
        'rol_etiqueta': rol_etiqueta,
    }
