# Importa os para validar extensiones de archivos de imagen
import os
# Importa Pillow para verificar integridad real de imágenes subidas
from PIL import Image, UnidentifiedImageError
# Importa expresiones regulares para extraer valores numéricos de las cantidades
import re
# Importa el paginador nativo de Django para dividir registros sin usar JavaScript
from django.core.paginator import Paginator
# Importa funciones de atajo para renderizar vistas, redirigir y buscar objetos
from django.shortcuts import render, redirect, get_object_or_404
# Importa los modelos del centro de acopio y donaciones
from .models import Donacion, Alimento, CategoriaAlimento, CentroAcopio, MovimientoInventario, Notificacion
# Importación local para notificar únicamente al donante sobre su nueva entrega
from alertas.utils.notificaciones import notificar_donacion_registrada

# Importa utilidades de zona horaria para validar fechas contra el día actual
from django.utils import timezone
# Importa el sistema de mensajes de Django para avisos de validación (ej. perfil incompleto)
from django.contrib import messages
# Importa el decorador para exigir sesión iniciada en vistas protegidas
from django.contrib.auth.decorators import login_required
# Importa validadores centralizados y sanitización de entradas
from users.validators import (
    limpiar_texto_seguro,
    validar_direccion,
    validar_fecha_caducidad,
    validar_fecha_entrega,
    validar_rango_horario,
    validar_razon_social,
    validar_telefono,
)
# Importa validación estricta de perfil completo
from users.views import perfil_completo


# Función auxiliar para redirigir a 'perfil' si el usuario tiene perfil incompleto al intentar gestionar donaciones
def _redirigir_si_perfil_incompleto(request, es_receptor=False):
    if request.user.is_authenticated and not perfil_completo(request.user):
        if es_receptor or hasattr(request.user, 'receptor'):
            messages.warning(
                request,
                "Para completar tu cuenta de Receptor y gestionar donaciones, primero debes llenar correctamente tu Nombre de la Organización, Teléfono (10 a 15 dígitos) y Dirección.",
            )
        else:
            messages.warning(
                request,
                "Para gestionar donaciones, primero debes completar correctamente tu Nombre/Razón Social, Teléfono (10 a 15 dígitos) y Dirección.",
            )
        return redirect('perfil')
    return None


# Función que determina y guarda en sesión si el usuario opera bajo el rol de Receptor o Donante
def _es_rol_receptor(request):
    # Verifica primero si hay un usuario autenticado para aplicar su rol real de base de datos
    if request.user.is_authenticated:
        # Si la cuenta pertenece al modelo Receptor, fuerza siempre el modo receptor
        if hasattr(request.user, 'receptor'):
            request.session['rol_activo'] = 'receptor'
            return True
        # Si la cuenta pertenece al modelo Donante, fuerza siempre el modo donante (impide usar ?rol=receptor)
        if hasattr(request.user, 'donante'):
            request.session['rol_activo'] = 'donante'
            return False

    # Solo para cuentas genéricas (ej. administrador), lee el parámetro 'rol' de GET o POST
    rol_param = request.GET.get('rol') or request.POST.get('rol')
    # Si el parámetro recibido es válido, lo guarda en la sesión
    if rol_param in ('receptor', 'donante'):
        request.session['rol_activo'] = rol_param
        request.session.modified = True
    # Retorna True si se pidió explícitamente modo receptor
    if rol_param == 'receptor':
        return True
    # Retorna False si se pidió explícitamente modo donante
    if rol_param == 'donante':
        return False
    # Si no hubo parámetro, consulta el último rol guardado en la sesión
    return request.session.get('rol_activo') == 'receptor'


# Función que obtiene y filtra las donaciones respetando el encapsulamiento de cada rol
def _obtener_lista_donaciones(request, modo='consulta', categoria='TODAS', es_receptor=False, busqueda=''):
    # Si el usuario está autenticado, aplica los métodos encapsulados del modelo Usuario
    if request.user.is_authenticated:
        # Si se consulta el historial del receptor, obtiene solo las gestionadas por esa cuenta
        if modo == 'historial':
            queryset = list(request.user.obtener_mi_historial_receptor())
        # Si es el rol Receptor en consulta general, obtiene todas las donaciones disponibles para analizar
        elif es_receptor:
            queryset = list(request.user.obtener_donaciones_para_receptor())
        # Si es el rol Donante en Mis Donaciones, obtiene únicamente sus propias entregas
        else:
            queryset = list(request.user.obtener_mis_donaciones())
    # Si no hay sesión iniciada, retorna lista vacía por seguridad de encapsulamiento
    else:
        queryset = []

    # Cuenta el total de registros antes de aplicar el filtro de categoría o búsqueda
    total_general = len(queryset)
    # Normaliza texto de búsqueda (permite buscar por folio #001, alimento, donante o categoría)
    termino = (busqueda or '').strip().lower()
    termino_sin_numeral = termino.lstrip('#')
    # Inicializa la lista de diccionarios formateados para la plantilla HTML
    donaciones = []

    # Recorre cada objeto Donacion obtenido de la base de datos
    for d in queryset:
        # Obtiene la clave de categoría del alimento o asigna 'OTRO' por defecto
        clave_cat = d.alimento.clasificacion if d.alimento else 'OTRO'
        # Si se seleccionó una categoría específica y no coincide, omite este registro
        if categoria and categoria != 'TODAS' and clave_cat != categoria:
            continue

        # Determina el nombre del donante a mostrar en la tabla
        donante_txt = (
            d.nombre_donante
            or (d.donante.nombre_local if d.donante and d.donante.nombre_local else None)
            or (d.usuario_donante.username if d.usuario_donante else None)
            or (d.donante.username if d.donante else 'Donante General')
        )
        alimento_txt = d.alimento.nombre if d.alimento else 'Alimento'
        clasificacion_txt = d.alimento.get_clasificacion_display() if d.alimento else 'Otro'
        folio_str = f"{d.id:03d}"

        # Si hay búsqueda por nombre/folio/donante, descarta registros que no coincidan
        if termino:
            coincide = (
                termino in alimento_txt.lower()
                or termino in donante_txt.lower()
                or termino in clasificacion_txt.lower()
                or termino_sin_numeral in folio_str
                or termino_sin_numeral == str(d.id)
            )
            if not coincide:
                continue

        # Formatea la fecha de caducidad en día/mes/año
        caducidad_txt = (
            d.fecha_caducidad.strftime('%d/%m/%Y')
            if d.fecha_caducidad
            else (
                d.alimento.fecha_caducidad.strftime('%d/%m/%Y')
                if d.alimento and d.alimento.fecha_caducidad
                else 'No aplica'
            )
        )
        # Agrega el diccionario con todos los atributos encapsulados para la vista HTML
        donaciones.append({
            'id': folio_str,
            'raw_id': d.id,
            'donante': donante_txt,
            'alimento': alimento_txt,
            'clasificacion': clasificacion_txt,
            'clasificacion_clave': clave_cat,
            'cantidad': d.cantidad,
            'peso': f"{float(d.peso_kg):g} kg" if d.peso_kg else '1 kg',
            'tipo': d.get_tipo_display(),
            'caducidad': caducidad_txt,
            'ubicacion': d.alimento.ubicacion_almacen if d.alimento and d.alimento.ubicacion_almacen else 'Recepción Acopio',
            'estado': d.estado,
            'feedback': d.feedback,
            # Usa la imagen base64 o, si existe archivo subido en ImageField, su URL pública
            'evidencia_imagen': d.evidencia_imagen or (d.imagen_evidencia.url if d.imagen_evidencia else ''),
        })
    # Retorna la lista filtrada y el conteo general
    return donaciones, total_general


# Vista de detalle completo de una donación (mezcla del commit 67de301 con encapsulamiento por rol)
@login_required
def detalle_donacion(request, donacion_id):
    # Recupera la donación junto con su alimento y donante asociados o retorna 404 si no existe
    donacion = get_object_or_404(Donacion.objects.select_related('alimento', 'donante', 'receptor'), id=donacion_id)
    # Verifica si el usuario actual es Donante para impedir que consulte donaciones de otros donantes
    if hasattr(request.user, 'donante'):
        es_propietario = (
            donacion.usuario_donante_id == request.user.pk
            or donacion.donante_id == request.user.pk
        )
        if not es_propietario:
            return redirect('/alertas/consultarDonaciones/?rol=donante')
    # Si el usuario actual es Receptor, impide ver donaciones ya atendidas por otro receptor distinto
    elif hasattr(request.user, 'receptor'):
        atendida_por_otro = (
            (donacion.usuario_receptor_id is not None and donacion.usuario_receptor_id != request.user.pk)
            or (donacion.receptor_id is not None and donacion.receptor_id != request.user.pk)
        )
        if atendida_por_otro:
            return redirect('/alertas/consultarDonaciones/?rol=receptor')

    # Renderiza la plantilla de detalle que hereda de users/dashboard.html
    return render(request, 'alertas/responderDonacion.html', {'donacion': donacion})


# Función auxiliar compartida que procesa decisiones del Receptor tanto en Consulta como en Historial
def _procesar_accion_receptor(request):
    # Bloquea acciones de gestión si el perfil del usuario está incompleto
    redir = _redirigir_si_perfil_incompleto(request, es_receptor=True)
    if redir:
        return redir

    # Obtiene el identificador de la donación a modificar, regresar o eliminar
    donacion_id = request.POST.get('donacion_id')
    # Obtiene la acción solicitada (Aceptado, Reservado, Rechazado, Regresar, GuardarFeedback o Eliminar)
    accion = (request.POST.get('nuevo_estado') or '').strip()
    # Obtiene el comentario de retroalimentación (feedback) escrito por el receptor
    comentario_feedback = request.POST.get('feedback')

    # Si se proporcionó un ID de donación válido, busca el registro en la base de datos
    if donacion_id:
        # Recupera la donación junto con su alimento asociado
        donacion = get_object_or_404(Donacion.objects.select_related('alimento'), pk=donacion_id)
        # Encapsulamiento: impide modificar donaciones ya atendidas por otro receptor distinto
        ya_asignada_a_otro = (
            (donacion.usuario_receptor_id is not None and donacion.usuario_receptor_id != request.user.pk)
            or (donacion.receptor_id is not None and donacion.receptor_id != request.user.pk)
        )
        if not ya_asignada_a_otro:
            # Si el receptor presionó el botón para quitar/eliminar la donación
            if accion == 'Eliminar':
                donacion.eliminar_por_receptor()
            # Si el receptor decidió regresar la donación al menú de Consultar Donaciones (por error)
            elif accion == 'Regresar':
                donacion.regresar_a_consulta(
                    request.user,
                    comentario_feedback=comentario_feedback,
                )
            # Si el receptor guardó únicamente el motivo/feedback sin cambiar el estado
            elif accion == 'GuardarFeedback':
                donacion.aplicar_decision_receptor(
                    request.user,
                    nuevo_estado=None,
                    comentario_feedback=comentario_feedback,
                )
            # Si el receptor seleccionó Aceptar, Reservar o Rechazar la donación (o corrigió su estado)
            elif accion in ('Aceptado', 'Reservado', 'Rechazado', 'Recibido'):
                donacion.aplicar_decision_receptor(
                    request.user,
                    nuevo_estado=accion,
                    comentario_feedback=comentario_feedback,
                )
    return None


# Vista para consultar donaciones (Donante ve solo las suyas; Receptor ve todas las que están por atender)
@login_required
def consultarDonaciones(request):
    # Verifica si la vista se abre como Receptor o como Donante
    es_receptor = _es_rol_receptor(request)

    # Si es receptor con perfil incompleto, lo manda a Mi Perfil antes de mostrar la tabla
    if es_receptor:
        redir = _redirigir_si_perfil_incompleto(request, es_receptor=True)
        if redir:
            return redir

    # Define la cadena del rol activo para mantenerla en los enlaces de paginación
    rol_actual = 'receptor' if es_receptor else 'donante'
    # Lee la categoría seleccionada en el filtro superior
    categoria_actual = request.GET.get('categoria') or request.POST.get('categoria') or 'TODAS'
    # Lee el término de búsqueda por nombre/folio/donante
    busqueda_actual = limpiar_texto_seguro(request.GET.get('q') or request.POST.get('q') or '', max_len=80)
    # Lee el número de página actual
    pagina_actual = request.GET.get('page') or request.POST.get('page') or 1

    # Procesa las acciones enviadas por método POST desde los formularios de la tabla
    if request.method == 'POST' and es_receptor:
        redir = _procesar_accion_receptor(request)
        if redir:
            return redir
        # Redirige a la misma página, categoría y búsqueda tras procesar la acción en Python
        return redirect(
            f"/alertas/consultarDonaciones/?rol={rol_actual}&categoria={categoria_actual}&q={busqueda_actual}&page={pagina_actual}"
        )

    # Obtiene la lista de donaciones respetando el encapsulamiento del rol activo
    donaciones_filtradas, total_general = _obtener_lista_donaciones(
        request,
        modo='consulta',
        categoria=categoria_actual,
        es_receptor=es_receptor,
        busqueda=busqueda_actual,
    )
    # Pagina los resultados de 5 en 5 usando Paginator de Django
    paginator = Paginator(donaciones_filtradas, 5)
    # Obtiene los registros correspondientes a la página solicitada
    page_obj = paginator.get_page(pagina_actual)

    # Renderiza la plantilla enviando el contexto procesado en Python
    return render(request, 'alertas/consultarDonaciones.html', {
        'donaciones': page_obj,
        'page_obj': page_obj,
        'total_registros': len(donaciones_filtradas),
        'total_general': total_general,
        'categoria_actual': categoria_actual,
        'busqueda_actual': busqueda_actual,
        'rol_actual': rol_actual,
        'es_receptor': es_receptor,
    })


# Vista de Historial exclusivo y encapsulado para la cuenta del Receptor autenticada
@login_required
def historialDonaciones(request):
    # Sincroniza el rol activo como receptor
    es_receptor = _es_rol_receptor(request)
    # Un donante no tiene acceso al historial de receptores
    if not es_receptor:
        return redirect('/alertas/consultarDonaciones/?rol=donante')
    # Si el receptor tiene perfil incompleto, lo redirige a Mi Perfil también en GET
    redir = _redirigir_si_perfil_incompleto(request, es_receptor=True)
    if redir:
        return redir
    # Define la etiqueta de rol para conservarla en la navegación
    rol_actual = 'receptor' if es_receptor else 'donante'
    # Obtiene la categoría filtrada por GET o POST
    categoria_actual = request.GET.get('categoria') or request.POST.get('categoria') or 'TODAS'
    # Obtiene el término de búsqueda por nombre/folio/donante
    busqueda_actual = limpiar_texto_seguro(request.GET.get('q') or request.POST.get('q') or '', max_len=80)
    # Obtiene el número de página actual por GET o POST
    pagina_actual = request.GET.get('page') or request.POST.get('page') or 1

    # Permite al receptor corregir estado, editar comentarios o regresar la donación a Consultar Donaciones
    if request.method == 'POST' and es_receptor:
        redir = _procesar_accion_receptor(request)
        if redir:
            return redir
        return redirect(
            f"/alertas/historialDonaciones/?rol={rol_actual}&categoria={categoria_actual}&q={busqueda_actual}&page={pagina_actual}"
        )

    # Consulta únicamente el historial de donaciones aceptadas, rechazadas o reservadas por este receptor
    donaciones_filtradas, total_general = _obtener_lista_donaciones(
        request,
        modo='historial',
        categoria=categoria_actual,
        es_receptor=True,
        busqueda=busqueda_actual,
    )
    # Divide el historial en páginas de 5 registros con Django Paginator
    paginator = Paginator(donaciones_filtradas, 5)
    # Obtiene la página solicitada
    page_obj = paginator.get_page(pagina_actual)

    # Renderiza la plantilla de historial con sus datos encapsulados
    return render(request, 'alertas/historialDonaciones.html', {
        'donaciones': page_obj,
        'page_obj': page_obj,
        'total_registros': len(donaciones_filtradas),
        'total_general': total_general,
        'categoria_actual': categoria_actual,
        'busqueda_actual': busqueda_actual,
        'rol_actual': rol_actual,
        'es_receptor': es_receptor,
    })


# Vista que procesa en Python el registro de nuevas donaciones con validación sanitaria, horaria y de sanitización
@login_required
def cargarDonaciones(request):
    # Un receptor no puede subir donaciones desde el flujo de donante
    if hasattr(request.user, 'receptor'):
        return redirect('dashboardReceptor')
    # Fija el rol en sesión como donante al abrir el formulario de carga
    request.session['rol_activo'] = 'donante'

    # Exige que el perfil del donante esté completo y con datos válidos (no corruptos) antes de donar
    if request.user.is_authenticated and hasattr(request.user, 'donante'):
        if not perfil_completo(request.user):
            messages.warning(
                request,
                "Para subir una donación, primero debes completar correctamente tu Nombre/Razón Social, Teléfono y Dirección.",
            )
            return redirect('perfil')

    # Fecha actual del servidor en formato ISO (YYYY-MM-DD) para el atributo HTML5 min=""
    fecha_hoy_iso = timezone.localdate().isoformat()

    # Si el formulario fue enviado mediante POST, valida TODAS las reglas de negocio antes de guardar
    if request.method == 'POST':
        errores = []

        # Captura valores crudos para validar y preservar en caso de error
        nombre_donante_raw = request.POST.get('nombre_donante', '')
        telefono_raw = request.POST.get('telefono', '')
        direccion_raw = request.POST.get('direccion', '')
        titulo_raw = request.POST.get('descripcion_contenido') or request.POST.get('titulo') or ''
        clasificacion = (
            request.POST.get('tipo_de_categoria_comida')
            or request.POST.get('clasificacion')
            or 'OTRO'
        ).strip() or 'OTRO'
        tipo = request.POST.get('tipo', '').strip()
        num_cantidad_raw = (
            request.POST.get('numero_cantidad')
            or request.POST.get('num_cantidad')
            or ''
        ).strip()
        txt_unidad = limpiar_texto_seguro(
            request.POST.get('tipo_de_unidad_medida') or request.POST.get('txt_unidad') or '',
            max_len=40,
        )
        cantidad_directa = limpiar_texto_seguro(request.POST.get('cantidad', ''), max_len=60)
        fecha_caducidad_raw = request.POST.get('fecha_caducidad', '').strip()
        tipo_de_conservacion = limpiar_texto_seguro(request.POST.get('tipo_de_conservacion', ''), max_len=50)
        metodo_entrega = limpiar_texto_seguro(request.POST.get('metodo_entrega', 'A_CONVENIR'), max_len=50) or 'A_CONVENIR'
        fecha_entrega_raw = request.POST.get('fecha_entrega', '').strip()
        hora_desde_raw = request.POST.get('hora_desde', '').strip()
        hora_hasta_raw = request.POST.get('hora_hasta', '').strip()
        notas_entrega = limpiar_texto_seguro(request.POST.get('notas_entrega', ''), max_len=250)
        declaracion = request.POST.get('declaracion') in ('on', 'si', 'True', 'true')

        # 1) Validación y sanitización de datos del donante (impide propagar teléfonos/textos corruptos)
        nombre_donante_limpio, err_nom = validar_razon_social(nombre_donante_raw, etiqueta='Nombre o Razón Social')
        if err_nom:
            errores.append(err_nom)

        telefono_limpio, err_tel = validar_telefono(telefono_raw)
        if err_tel:
            errores.append(err_tel)

        direccion_limpia, err_dir = validar_direccion(direccion_raw)
        if err_dir:
            errores.append(err_dir)

        # 2) Validación de descripción del alimento y cantidad positiva
        titulo = limpiar_texto_seguro(titulo_raw, max_len=150)
        if len(titulo) < 3:
            errores.append('La descripción del contenido debe tener al menos 3 caracteres válidos.')

        if num_cantidad_raw:
            try:
                cantidad_num = float(num_cantidad_raw)
                if cantidad_num <= 0 or cantidad_num > 100000:
                    errores.append('La cantidad debe ser un número mayor a 0 y menor o igual a 100,000.')
            except ValueError:
                cantidad_num = 0.0
                errores.append('La cantidad debe ser un valor numérico válido.')
        elif cantidad_directa:
            match_num = re.search(r'(\d+(?:\.\d+)?)', cantidad_directa)
            cantidad_num = float(match_num.group(1)) if match_num else 0.0
            if cantidad_num <= 0:
                errores.append('La cantidad debe ser mayor a 0.')
        else:
            cantidad_num = 0.0
            errores.append('La cantidad es obligatoria.')

        # 3) Regla sanitaria crítica: bloquea alimentos caducados (fecha_caducidad >= hoy)
        fecha_caducidad, err_cad = validar_fecha_caducidad(fecha_caducidad_raw)
        if err_cad:
            errores.append(err_cad)

        # 4) Validación de fecha preferida de entrega (hoy <= fecha_entrega <= fecha_caducidad)
        fecha_entrega, err_fent = validar_fecha_entrega(fecha_entrega_raw, fecha_caducidad=fecha_caducidad)
        if err_fent:
            errores.append(err_fent)

        # 5) Regla cronológica de horario: bloquea inversión de rango (hora_desde >= hora_hasta)
        hora_desde, hora_hasta, err_hora = validar_rango_horario(hora_desde_raw, hora_hasta_raw)
        if err_hora:
            errores.append(err_hora)

        # 6) Declaración obligatoria de responsabilidad e higiene
        if not declaracion:
            errores.append('Debes aceptar la Declaración de Responsabilidad e Higiene para publicar la donación.')

        # 7) Validación estricta de evidencia fotográfica (solo JPEG/PNG/WEBP reales y <= 5 MB)
        archivo_imagen = request.FILES.get('imagen_evidencia_donacion') or request.FILES.get('imagen')
        if archivo_imagen:
            tipos_permitidos = {'image/jpeg', 'image/png', 'image/webp'}
            extensiones_permitidas = {'.jpg', '.jpeg', '.png', '.webp'}
            max_bytes = 5 * 1024 * 1024  # 5 MB
            ext = os.path.splitext(archivo_imagen.name or '')[1].lower()
            mime = (getattr(archivo_imagen, 'content_type', '') or '').lower()

            if mime not in tipos_permitidos or ext not in extensiones_permitidas:
                errores.append(
                    'La evidencia fotográfica solo acepta imágenes válidas en formato JPG, PNG o WEBP.'
                )
            elif archivo_imagen.size > max_bytes:
                errores.append(
                    'La imagen supera el límite máximo permitido de 5 MB.'
                )
            else:
                try:
                    with Image.open(archivo_imagen) as img_check:
                        img_check.verify()
                    archivo_imagen.seek(0)
                except (UnidentifiedImageError, OSError):
                    errores.append(
                        'El archivo seleccionado no es una imagen válida o está dañado.'
                    )

        # Si existe al menos un error, rechaza el guardado y re-renderiza el formulario preservando datos
        if errores:
            form_data = {
                'nombre': nombre_donante_raw.strip(),
                'telefono': telefono_raw.strip(),
                'direccion': direccion_raw.strip(),
                'clasificacion': clasificacion,
                'numero_cantidad': num_cantidad_raw,
                'unidad': txt_unidad,
                'descripcion_contenido': titulo_raw.strip(),
                'fecha_caducidad': fecha_caducidad_raw,
                'tipo_de_conservacion': tipo_de_conservacion,
                'metodo_entrega': metodo_entrega,
                'fecha_entrega': fecha_entrega_raw,
                'hora_desde': hora_desde_raw,
                'hora_hasta': hora_hasta_raw,
                'notas_entrega': notas_entrega,
                'declaracion': declaracion,
            }
            return render(request, 'alertas/cargarDonaciones.html', {
                'datos': form_data,
                'errores': errores,
                'fecha_hoy': fecha_hoy_iso,
            })

        # Deduce el tipo de alimento según la categoría si no se envió explícitamente
        if not tipo:
            if clasificacion == 'AGUA_EMBOTELLADA':
                tipo = 'BEBIDA'
            elif clasificacion == 'COMIDA_PREPARADA':
                tipo = 'PREPARADO'
            elif clasificacion in ('FRUTAS_VERDURAS', 'LACTEOS', 'PROTEINAS_CARNES', 'PANADERIA'):
                tipo = 'PERECEDERO'
            else:
                tipo = 'NO_PERECEDERO'

        # Construye la cantidad legible evitando duplicar la unidad
        if num_cantidad_raw:
            if txt_unidad and txt_unidad.lower() not in num_cantidad_raw.lower():
                cantidad_txt = f"{num_cantidad_raw} {txt_unidad}"
            else:
                cantidad_txt = num_cantidad_raw
        else:
            cantidad_txt = cantidad_directa or '1 unidad'

        descripcion = limpiar_texto_seguro(
            request.POST.get('descripcion') or tipo_de_conservacion or titulo,
            max_len=300,
        )
        requiere_frio = tipo_de_conservacion in ('REFRIGERADO', 'CONGELADO')

        # La imagen se guarda únicamente como archivo físico en MEDIA_URL (sin duplicar Base64 en SQLite)
        evidencia_data_uri = ''

        # Obtiene el centro de acopio principal y la categoría correspondiente
        centro = CentroAcopio.objects.first()
        categoria = CategoriaAlimento.objects.filter(clave=clasificacion).first()

        # Mapea siglas o nombres de unidad a las opciones normalizadas del modelo Alimento
        mapa_unidad_alimento = {
            'kg': 'KILOGRAMO',
            'kilogramo': 'KILOGRAMO',
            'kilogramos': 'KILOGRAMO',
            'l': 'LITRO',
            'litro': 'LITRO',
            'litros': 'LITRO',
            'cajas': 'CAJA',
            'caja': 'CAJA',
            'porc': 'PORCION',
            'porcion': 'PORCION',
            'porciones': 'PORCION',
            'pzas': 'UNIDAD',
            'piezas': 'UNIDAD',
            'unidad': 'UNIDAD',
            'unidades': 'UNIDAD',
        }
        unidad_modelo = mapa_unidad_alimento.get(txt_unidad.strip().lower(), 'UNIDAD')

        # Crea el registro del alimento en el inventario del centro de acopio
        alimento = Alimento.objects.create(
            nombre=titulo,
            categoria=categoria,
            clasificacion=clasificacion,
            tipo=tipo,
            cantidad=cantidad_num,
            unidad_medida=unidad_modelo,
            peso_unitario_kg=1.0,
            fecha_caducidad=fecha_caducidad,
            requiere_refrigeracion=requiere_frio,
            estado='DISPONIBLE',
            descripcion=descripcion,
            centro_acopio=centro,
        )

        # Obtiene el perfil Donante y define el nombre visible del donante
        donante_obj = getattr(request.user, 'donante', None) if request.user.is_authenticated else None
        nombre_donante = (
            nombre_donante_limpio
            or (donante_obj.nombre_local if donante_obj and donante_obj.nombre_local else None)
            or (request.user.username if request.user.is_authenticated else 'Donante Directo')
        )

        # Crea la donación encapsulada al Donante (receptor vacío hasta ser atendida) con datos validados
        nueva_donacion = Donacion.objects.create(
            donante=donante_obj,
            usuario_donante=request.user if request.user.is_authenticated else None,
            nombre_donante=nombre_donante,
            receptor=None,
            usuario_receptor=None,
            centro_acopio=centro,
            alimento=alimento,
            cantidad=cantidad_txt,
            peso_kg=cantidad_num,
            tipo=tipo,
            estado='Recibido',
            direccion_entrega=direccion_limpia,
            evidencia_imagen=evidencia_data_uri,
            fecha_caducidad=fecha_caducidad,
            descripcion=descripcion,
            telefono_contacto=telefono_limpio,
            tipo_conservacion=tipo_de_conservacion,
            requiere_refrigeracion=requiere_frio,
            metodo_envio=metodo_entrega,
            fecha_entrega=fecha_entrega,
            hora_desde=hora_desde,
            hora_hasta=hora_hasta,
            notas_entrega=notas_entrega,
            imagen_evidencia=archivo_imagen,
            declaracion_aceptada=declaracion,
        )

        # Registra el movimiento de entrada en la bitácora del inventario
        MovimientoInventario.objects.create(
            alimento=alimento,
            centro_acopio=centro,
            tipo_movimiento='ENTRADA',
            cantidad=cantidad_num,
            responsable=request.user if request.user.is_authenticated else None,
            motivo='Registro desde formulario de Nueva Donación',
        )

        # Genera las notificaciones para el donante y para los receptores (incluyendo alerta de alto riesgo)
        notificar_donacion_registrada(nueva_donacion)

        # Redirige a Mis Donaciones para que el donante vea reflejada su entrega
        return redirect('/alertas/consultarDonaciones/?rol=donante')

    # Prellena los datos del donante en GET usando su perfil validado
    datos_donante = {
        'nombre': '',
        'telefono': '',
        'direccion': '',
    }
    if request.user.is_authenticated and hasattr(request.user, 'donante'):
        perfil = request.user.donante
        datos_donante['nombre'] = perfil.nombre_local or request.user.username
        datos_donante['telefono'] = getattr(perfil, 'telefono', '')
        datos_donante['direccion'] = getattr(perfil, 'direccion', '')

    # Muestra el formulario de carga con los datos prellenados y la fecha mínima permitida (hoy)
    return render(request, 'alertas/cargarDonaciones.html', {
        'datos': datos_donante,
        'fecha_hoy': fecha_hoy_iso,
    })


# Protege la vista para que solo usuarios con sesión iniciada puedan ver y gestionar sus notificaciones
@login_required
def mis_notificaciones(request):
    """
    Muestra la vista de la tabla completa de notificaciones del usuario actual
    y procesa las acciones POST para marcar una o todas las notificaciones como leídas.
    """
    # Si el usuario presionó un botón de acción (marcar leída o marcar todas)
    if request.method == 'POST':
        # Obtiene el tipo de acción enviado por el formulario oculto
        accion = request.POST.get('accion', '').strip()
        # Si solicitó marcar todas sus notificaciones pendientes como leídas (respetando rol_destino)
        if accion == 'marcar_todas':
            qs_marcar = Notificacion.objects.filter(destiny=request.user, read=False)
            if hasattr(request.user, 'donante'):
                qs_marcar = qs_marcar.filter(rol_destino__in=['donante', 'general'])
            elif hasattr(request.user, 'receptor'):
                qs_marcar = qs_marcar.filter(rol_destino__in=['receptor', 'general'])
            qs_marcar.update(read=True)
        # Si solicitó marcar como leída una notificación individual
        elif accion == 'marcar_leida':
            # Lee el identificador de la notificación seleccionada
            notif_id = request.POST.get('notif_id')
            # Actualiza solo si pertenece al usuario autenticado (encapsulamiento)
            if notif_id:
                Notificacion.objects.filter(pk=notif_id, destiny=request.user).update(read=True)
        # Redirige a la misma vista para reflejar los cambios y evitar reenvío del formulario
        return redirect('mis_notificaciones')

    # Obtiene únicamente las notificaciones dirigidas al usuario en sesión
    notificaciones = Notificacion.objects.filter(destiny=request.user)

    # Filtra por rol real de la cuenta (incluyendo 'general') para mantener coherencia con la campanita
    if hasattr(request.user, 'donante'):
        notificaciones = notificaciones.filter(rol_destino__in=['donante', 'general'])
    elif hasattr(request.user, 'receptor'):
        notificaciones = notificaciones.filter(rol_destino__in=['receptor', 'general'])

    # Contexto enviado al template de la tabla completa (que hereda de users/dashboard.html)
    contexto = {
        'notificaciones': notificaciones,
    }
    return render(request, 'alertas/mis_notificaciones.html', contexto)