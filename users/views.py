# Librerías de Python
import csv
from collections import Counter, defaultdict
from datetime import timedelta

# Funciones y herramientas de Django
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db.models import Sum, Q, Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect
from django.utils import timezone

# Modelos de usuarios
from .models import Usuario, Donante, Receptor

# Generadores de PDF y Excel (.xlsx)
from .pdf_utils import generar_pdf_donante, generar_pdf_receptor
from .excel_utils import generar_excel_donante, generar_excel_receptor

# Validadores
from .validators import (
    limpiar_texto_seguro,
    validar_correo_estricto,
    validar_direccion,
    validar_razon_social,
    validar_telefono,
)

# Modelos de alertas y donaciones
from alertas.models import Notificacion, Alimento, Donacion

# Vista de inicio de sesión que respeta la casilla "Recordarme"
class HambreCeroLoginView(LoginView):
    template_name = 'users/login.html'

    def form_valid(self, form):
        remember_me = self.request.POST.get('remember_me') == 'on'
        if not remember_me:
            # La sesión caduca al cerrar el navegador si desmarcó "Recordarme"
            self.request.session.set_expiry(0)
        else:
            # Sesión persistente de 14 días si dejó marcado "Recordarme"
            self.request.session.set_expiry(1209600)
        return super().form_valid(form)


# Calcula las métricas del dashboard respetando el encapsulamiento del rol activo
def _obtener_contexto_dashboard(request, es_receptor=False):
    # Si el usuario está en modo Receptor, contabiliza todas las donaciones visibles en acopio
    if es_receptor:
        donaciones_qs = request.user.obtener_donaciones_para_receptor()
    # Si el usuario está en modo Donante, contabiliza únicamente sus propias entregas
    else:
        donaciones_qs = request.user.obtener_mis_donaciones()

    pendientes_qs = Notificacion.objects.filter(
        destiny=request.user,
        read=False,
    )
    # Cuenta el total de donaciones correspondientes al rol
    total_donaciones = donaciones_qs.count()
    # Suma el peso en kilogramos de dichas donaciones
    suma_peso = donaciones_qs.aggregate(total=Sum('peso_kg'))['total'] or 0
    # Da formato legible al peso acumulado en KG
    peso_formateado = f"{float(suma_peso):,.1f} KG".replace('.0 KG', ' KG')

    # Retorna el diccionario de contexto para la plantilla del dashboard
    return {
        'total_donaciones': total_donaciones,
        'peso_total': peso_formateado,
        'estatus': 'ACTIVO' if total_donaciones > 0 else 'SIN REGISTROS',
        'donaciones': donaciones_qs,
        'es_receptor': es_receptor,
    }


# Redirige al panel correspondiente según el tipo de cuenta del usuario autenticado
@login_required
def dashboard(request):
    # Si el usuario tiene perfil de Donante, activa el rol donante y redirige a su panel
    if hasattr(request.user, 'donante'):
        request.session['rol_activo'] = 'donante'
        return redirect('dashboardDonante')
    # Si el usuario tiene perfil de Receptor, activa el rol receptor y redirige a su panel
    elif hasattr(request.user, 'receptor'):
        request.session['rol_activo'] = 'receptor'
        return redirect('dashboardReceptor')
    # Si la sesión actual estaba en modo receptor, mantiene ese panel
    elif request.session.get('rol_activo') == 'receptor':
        return redirect('dashboardReceptor')
    # Por defecto muestra el dashboard en modo donante con sus métricas encapsuladas
    else:
        request.session['rol_activo'] = 'donante'
        context = _obtener_contexto_dashboard(request, es_receptor=False)
        return render(request, 'users/dashboard.html', context)


# Renderiza el panel exclusivo del Donante con las métricas de sus propias entregas
@login_required
def dashboardDonante(request):
    # Verifica si la cuenta es de tipo Receptor para impedir que entre al panel de Donante
    if hasattr(request.user, 'receptor'):
        # Redirige automáticamente al panel correspondiente de Receptor
        return redirect('dashboardReceptor')
    # Establece el rol activo en sesión como donante
    request.session['rol_activo'] = 'donante'
    # Obtiene las métricas encapsuladas únicamente para este donante
    context = _obtener_contexto_dashboard(request, es_receptor=False)
    # Renderiza la plantilla que hereda de dashboard.html
    return render(request, 'users/dashboardDonante.html', context)


# Renderiza el panel exclusivo del Receptor con las métricas del centro de acopio
@login_required
def dashboardReceptor(request):
    # Verifica si la cuenta es de tipo Donante para impedir que entre al panel de Receptor
    if hasattr(request.user, 'donante'):
        # Redirige automáticamente al panel correspondiente de Donante
        return redirect('dashboardDonante')
    # Establece el rol activo en sesión como receptor
    request.session['rol_activo'] = 'receptor'
    # Obtiene las métricas encapsuladas para el receptor
    context = _obtener_contexto_dashboard(request, es_receptor=True)
    # Renderiza la plantilla que hereda de dashboard.html
    return render(request, 'users/dashboardReceptor.html', context)


# Gestiona el registro de nuevas cuentas de usuario como Donante o Receptor con validación estricta
def Sing_up(request):
    # Si se envió el formulario de registro por POST
    if request.method == 'POST':
        # Captura y limpia los datos ingresados por el usuario
        username = limpiar_texto_seguro(request.POST.get('username', ''), max_len=150)
        email_raw = request.POST.get('email', '')
        password = request.POST.get('password', '')
        confirm = request.POST.get('confirm_password', '')
        tipo = request.POST.get('UserTypes', '').strip()
        form_data = {'username': username, 'email': email_raw.strip(), 'UserTypes': tipo}

        # Valida nombre de usuario
        if len(username) < 3:
            messages.error(request, 'El nombre de usuario debe tener al menos 3 caracteres.')
            return render(request, 'users/Sing_up.html', {'form_data': form_data})

        # Valida formato sintáctico y dominio semántico del correo (bloquea typos como 'gmai.com')
        email, err_email = validar_correo_estricto(email_raw)
        if err_email:
            messages.error(request, err_email)
            return render(request, 'users/Sing_up.html', {'form_data': form_data})

        # Verifica que ambas contraseñas coincidan y tengan longitud mínima
        if password != confirm:
            messages.error(request, 'Las contraseñas no coinciden.')
            return render(request, 'users/Sing_up.html', {'form_data': form_data})
        if len(password) < 6:
            messages.error(request, 'La contraseña debe tener al menos 6 caracteres.')
            return render(request, 'users/Sing_up.html', {'form_data': form_data})

        # Valida tipo de usuario permitido
        if tipo not in ('Donante', 'Receptor'):
            messages.error(request, 'Selecciona un tipo de usuario válido (Donante o Receptor).')
            return render(request, 'users/Sing_up.html', {'form_data': form_data})

        # Verifica que el nombre de usuario y correo no estén duplicados
        if Usuario.objects.filter(username__iexact=username).exists():
            messages.error(request, 'Ese nombre de usuario ya existe.')
            return render(request, 'users/Sing_up.html', {'form_data': form_data})
        if Usuario.objects.filter(email__iexact=email).exists():
            messages.error(request, 'Ese correo electrónico ya está registrado.')
            return render(request, 'users/Sing_up.html', {'form_data': form_data})

        # Selecciona la clase Donante o Receptor según el rol elegido
        Modelo = Donante if tipo == 'Donante' else Receptor
        # Instancia el nuevo usuario con su nombre y correo normalizado
        user = Modelo(username=username, email=email)
        # Encripta la contraseña de forma segura
        user.set_password(password)
        # Guarda el usuario en la base de datos
        user.save()

        # Redirige a la pantalla de inicio de sesión
        return redirect('login')

    # Si es petición GET, muestra el formulario de registro
    return render(request, 'users/Sing_up.html')


# Muestra la pantalla de recuperación de contraseña
def reset_password(request):
    # Renderiza la plantilla informativa
    return render(request, 'users/reset_password.html')


# Guarda las preferencias de accesibilidad y apariencia en la sesión del usuario
@login_required
def configuracion(request):
    # Si el usuario guardó cambios mediante POST
    if request.method == 'POST':
        # Actualiza el estado del modo oscuro
        request.session['tema_oscuro'] = request.POST.get('tema_oscuro') == 'on'
        # Actualiza el estado de bordes de alto contraste
        request.session['alto_contraste'] = request.POST.get('alto_contraste') == 'on'
        # Actualiza la escala del tamaño de fuente
        request.session['tamano_fuente'] = request.POST.get('tamano_fuente', '100%')
        # Actualiza las notificaciones de caducidad
        request.session['notif_caducidad'] = request.POST.get('notif_caducidad') == 'on'

        # Marca la sesión como modificada
        request.session.modified = True
        # Redirige de vuelta a configuración
        return redirect('configuracion')

    # Muestra la plantilla de configuración con el estado real de cada preferencia
    return render(request, 'users/configuracion.html', {
        'notif_caducidad': request.session.get('notif_caducidad', True),
    })

# Verifica que telefono, dirección y razon social del usuario estén completos Y tengan formato válido
def perfil_completo(user):
    # Por defecto evalua al usuario base, por ejemplo un Administrador
    usuario = user
    # Variable para identificar el campo de razón social segun el rol
    campo = None
    # Si es Donante, evalua su registro propio y el campo nombre_local
    if hasattr(user, 'donante'):
        usuario = user.donante
        campo = 'nombre_local'
    # Si es Receptor, evalúa su registro propio y el campo nombre_org
    elif hasattr(user, 'receptor'):
        usuario = user.receptor
        campo = 'nombre_org'

    # Valida formato real de teléfono y dirección (no permite datos corruptos o basura)
    _, err_tel = validar_telefono(usuario.telefono)
    _, err_dir = validar_direccion(usuario.direccion)
    if err_tel or err_dir:
        return False
    # Si el rol tiene razón social/organización, también verifica que sea válida
    if campo:
        _, err_razon = validar_razon_social(getattr(usuario, campo, ''))
        if err_razon:
            return False
    return True


# Permite visualizar y actualizar los datos del perfil del usuario autenticado con validación estricta
@login_required
def perfil(request):
    # Obtiene la instancia del usuario en sesión
    usuario = request.user
    # Variable para identificar el campo de razón social según el rol
    campo_razon = None
    etiqueta_razon = 'Nombre / Razón Social'
    # Si es Donante, usa el campo nombre_local
    if hasattr(usuario, 'donante'):
        usuario = usuario.donante
        campo_razon = 'nombre_local'
        etiqueta_razon = 'Nombre del Local / Razón Social'
    # Si es Receptor, usa el campo nombre_org
    elif hasattr(usuario, 'receptor'):
        usuario = usuario.receptor
        campo_razon = 'nombre_org'
        etiqueta_razon = 'Nombre de la Organización'

    # Si se enviaron cambios por POST, valida y sanitiza todos los campos antes de persistir
    if request.method == 'POST':
        raw_tel = request.POST.get('telefono', '')
        raw_dir = request.POST.get('direccion', '')
        raw_razon = request.POST.get('razon_social', '')

        errores = []
        tel_limpio, err_tel = validar_telefono(raw_tel)
        if err_tel:
            errores.append(err_tel)

        dir_limpia, err_dir = validar_direccion(raw_dir)
        if err_dir:
            errores.append(err_dir)

        razon_limpia = ''
        if campo_razon:
            razon_limpia, err_razon = validar_razon_social(raw_razon, etiqueta=etiqueta_razon)
            if err_razon:
                errores.append(err_razon)

        # Si hay errores, NO guarda en base de datos y muestra cada error al usuario
        if errores:
            for err in errores:
                messages.error(request, err)
            return render(request, 'users/perfil.html', {
                'razon_social': raw_razon.strip(),
                'telefono_valor': raw_tel.strip(),
                'direccion_valor': raw_dir.strip(),
                'perfil_incompleto': not perfil_completo(request.user),
            })

        # Guarda únicamente datos validados y sanitizados
        usuario.telefono = tel_limpio
        usuario.direccion = dir_limpia
        if campo_razon:
            setattr(usuario, campo_razon, razon_limpia)
        usuario.save()
        messages.success(request, 'Perfil actualizado correctamente.')
        return redirect('perfil')

    # Obtiene el valor actual de los campos para mostrarlos en el formulario
    razon_social = getattr(usuario, campo_razon, '') if campo_razon else ''
    # Renderiza la vista de perfil indicando si aún falta completar datos obligatorios válidos
    return render(request, 'users/perfil.html', {
        'razon_social': razon_social,
        'telefono_valor': usuario.telefono,
        'direccion_valor': usuario.direccion,
        'perfil_incompleto': not perfil_completo(request.user),
    })


# Exporta el informe de donaciones respetando el encapsulamiento y el periodo elegido (todas, semana, dia)
@login_required
def exportar_informe(request):
    # Obtiene el formato deseado (pdf o csv) y el periodo seleccionado
    formato = request.GET.get('formato', 'pdf')
    periodo = request.GET.get('periodo', 'todas')
    # Determina si el usuario actual exporta como Receptor o como Donante respetando su rol real
    es_receptor = hasattr(request.user, 'receptor') or (
        not hasattr(request.user, 'donante') and request.session.get('rol_activo') == 'receptor'
    )

    # Obtiene las donaciones encapsuladas: para Receptor su historial de trabajo; para Donante sus entregas
    if es_receptor:
        donaciones_qs = request.user.obtener_mi_historial_receptor()
    else:
        donaciones_qs = request.user.obtener_mis_donaciones()

    # Aplica el filtro de periodo (último 1 día o última semana)
    ahora = timezone.now()
    if periodo == 'dia':
        limite = ahora - timedelta(days=1)
    elif periodo == 'semana':
        limite = ahora - timedelta(days=7)
    else:
        limite = None

    if limite is not None:
        if es_receptor:
            # Para el receptor filtra por fecha en que gestionó la donación (o fecha de registro si falta)
            donaciones_qs = donaciones_qs.filter(
                Q(fecha_recepcion__gte=limite)
                | Q(fecha_recepcion__isnull=True, fecha_registro__gte=limite)
            )
        else:
            donaciones_qs = donaciones_qs.filter(fecha_registro__gte=limite)

    # Si el formato elegido es PDF, genera la plantilla formal correspondiente a cada rol
    if formato == 'pdf':
        url_descarga_pdf = request.build_absolute_uri(
            f"/users/exportar-informe/?formato=pdf&periodo={periodo}"
        )
        if es_receptor:
            pdf_bytes = generar_pdf_receptor(
                request.user, donaciones_qs, periodo=periodo, url_descarga=url_descarga_pdf
            )
            nombre_archivo = f"informe_gestion_receptor_{periodo}.pdf"
        else:
            pdf_bytes = generar_pdf_donante(
                request.user, donaciones_qs, periodo=periodo, url_descarga=url_descarga_pdf
            )
            nombre_archivo = f"recibo_donacion_hambre_cero_{periodo}.pdf"

        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
        return response

    # Si el formato elegido es Excel (.xlsx), genera el libro formal de 3 hojas listo para BD
    if formato in ('xlsx', 'excel'):
        donaciones_opt = donaciones_qs.select_related(
            'alimento', 'donante', 'usuario_donante', 'usuario_receptor'
        )
        if es_receptor:
            xlsx_bytes = generar_excel_receptor(request.user, donaciones_opt, periodo=periodo)
            nombre_archivo = f"base_datos_gestion_receptor_{periodo}.xlsx"
        else:
            xlsx_bytes = generar_excel_donante(request.user, donaciones_opt, periodo=periodo)
            nombre_archivo = f"base_datos_donaciones_hambre_cero_{periodo}.xlsx"

        response = HttpResponse(
            xlsx_bytes,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
        return response

    # Prepara las filas del reporte CSV
    registros = []
    for d in donaciones_qs:
        caducidad_str = (
            d.fecha_caducidad.strftime('%d/%m/%Y')
            if d.fecha_caducidad
            else (
                d.alimento.fecha_caducidad.strftime('%d/%m/%Y')
                if d.alimento and d.alimento.fecha_caducidad
                else 'N/A'
            )
        )
        registros.append([
            d.alimento.nombre if d.alimento else 'Alimento',
            d.cantidad,
            d.get_tipo_display(),
            caducidad_str,
            d.estado,
        ])

    # Genera la respuesta en formato CSV compatible con Excel
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="informe_donaciones_{periodo}.csv"'
    response.write('\ufeff')

    writer = csv.writer(response)
    writer.writerow(['Alimento', 'Cantidad', 'Tipo', 'Caducidad', 'Estado'])
    for r in registros:
        writer.writerow(r)

    return response

def _a_float(valor):
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def _puede_ver_kpis_donante(user):
    return (
        hasattr(user, 'donante')
        or hasattr(user, 'administrador')
        or user.is_staff
        or user.is_superuser
    )


@login_required
def dashboard_kpis_donante(request):
    if not _puede_ver_kpis_donante(request.user):
        return redirect('perfil')

    qs = request.user.obtener_mis_donaciones()
    estados = (
        qs.values_list('estado', flat=True)
        .distinct()
        .order_by('estado')
    )

    return render(request, 'users/dashboardKpisDonante.html', {
        'estados_disponibles': [e for e in estados if e],
    })


@login_required
def api_kpis_donante(request):
    if not _puede_ver_kpis_donante(request.user):
        return JsonResponse({'error': 'Acceso solo para donantes'}, status=403)

    hoy = timezone.localdate()
    periodo = request.GET.get('periodo', '30')
    estado = request.GET.get('estado', 'ALL')
    modo_urgencia = request.GET.get('urgencia', 'actual')  # 'actual' o 'registro'

    qs = request.user.obtener_mis_donaciones().select_related('alimento')

    # 1. Filtro por periodo usando fecha_registro
    if periodo != 'ALL' and periodo.isdigit():
        fecha_inicio = hoy - timedelta(days=int(periodo))
        qs = qs.filter(fecha_registro__date__gte=fecha_inicio)

    # 2. Filtro por estado
    if estado != 'ALL':
        qs = qs.filter(estado=estado)

    # 3. Tarjetas resumen
    total = qs.count()
    estados_aprovechados = {'Aceptado', 'Reservado', 'Reservada', 'Entregada'}
    aprovechadas = qs.filter(estado__in=estados_aprovechados).count()
    tasa_aprovechamiento = round((aprovechadas / total) * 100, 1) if total else 0

    mapa_clasificacion = dict(Alimento.CLASIFICACION_CHOICES)
    mapa_estado = dict(Donacion.ESTADO_DONACION_CHOICES)
    mapa_tipo = dict(Alimento.TIPO_CHOICES)

    # 4. Gráfica: Categorías (alimento.clasificacion)
    filas_cat = (
        qs.values('alimento__clasificacion')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    categorias = {
        'labels': [
            mapa_clasificacion.get(f['alimento__clasificacion'], 'Otro')
            for f in filas_cat
        ],
        'values': [f['total'] for f in filas_cat],
    }

    # 5. Gráfica: Modalidad de entrega (metodo_envio)
    filas_log = (
        qs.values('metodo_envio')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    logistica = {
        'labels': [
            (f['metodo_envio'] or '').strip() or 'Sin especificar'
            for f in filas_log
        ],
        'values': [f['total'] for f in filas_log],
    }

    # 6. Gráfica: Estados de la donación
    filas_est = (
        qs.values('estado')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    estados_chart = {
        'labels': [
            mapa_estado.get(f['estado'], f['estado'] or 'Sin estado')
            for f in filas_est
        ],
        'values': [f['total'] for f in filas_est],
    }

    # 7. Recorrido único: peso (kg), raciones/personas, conservación y urgencia
    peso_total_kg = 0.0
    urgentes_count = 0
    raciones_ayudadas = 0.0
    raciones_potenciales = 0.0
    conteo_conservacion = Counter()
    buckets_urgencia = {
        'Caducados': 0,
        'Urgente (0-1 días)': 0,
        'Próximos (2-3 días)': 0,
        'Moderado (4-7 días)': 0,
        'Con margen (8+ días)': 0,
        'Sin fecha': 0,
    }

    for d in qs:
        peso_item = _a_float(d.peso_kg)
        if peso_item == 0 and d.alimento_id:
            peso_item = _a_float(d.alimento.peso_total_kg)
        peso_total_kg += peso_item

        if d.alimento_id:
            personas_por_pieza = _a_float(getattr(d.alimento, 'personas_por_pieza', 0))
            cantidad_alimento = _a_float(getattr(d.alimento, 'cantidad', 0))
            raciones_item = personas_por_pieza * cantidad_alimento
            raciones_potenciales += raciones_item
            if d.estado in estados_aprovechados:
                raciones_ayudadas += raciones_item

        cons = (d.tipo_conservacion or '').strip()
        if not cons:
            if d.requiere_refrigeracion or (d.alimento_id and d.alimento.requiere_refrigeracion):
                cons = 'Refrigerado'
            else:
                cons = mapa_tipo.get(d.tipo, 'No Perecedero')
        conteo_conservacion[cons] += 1

        fecha_cad = d.fecha_caducidad or (d.alimento.fecha_caducidad if d.alimento_id else None)
        if not fecha_cad:
            buckets_urgencia['Sin fecha'] += 1
            continue

        ref = timezone.localtime(d.fecha_registro).date() if modo_urgencia == 'registro' else hoy
        dias = (fecha_cad - ref).days

        if dias < 0:
            buckets_urgencia['Caducados'] += 1
        elif dias <= 1:
            buckets_urgencia['Urgente (0-1 días)'] += 1
            urgentes_count += 1
        elif dias <= 3:
            buckets_urgencia['Próximos (2-3 días)'] += 1
        elif dias <= 7:
            buckets_urgencia['Moderado (4-7 días)'] += 1
        else:
            buckets_urgencia['Con margen (8+ días)'] += 1

    conservacion_ordenada = conteo_conservacion.most_common()

    return JsonResponse({
        'resumen': {
            'total': total,
            'volumen': round(peso_total_kg, 2),
            'urgentes': urgentes_count,
            'tasa_aprovechamiento': tasa_aprovechamiento,
            'raciones_ayudadas': int(round(raciones_ayudadas)),
            'raciones_potenciales': int(round(raciones_potenciales)),
        },
        'categorias': categorias,
        'logistica': logistica,
        'conservacion': {
            'labels': [k for k, _ in conservacion_ordenada],
            'values': [v for _, v in conservacion_ordenada],
        },
        'estados': estados_chart,
        'urgencia': {
            'labels': list(buckets_urgencia.keys()),
            'values': list(buckets_urgencia.values()),
        },
    })

ETIQUETAS_ENTREGA = {
    'DONANTE_ENTREGA': 'El donante la lleva',
    'RECEPTOR_RECOGE': 'Yo la recojo',
    'A_CONVENIR': 'Lo acordamos',
}

ETIQUETAS_CONSERVACION = {
    'TEMPERATURA_AMBIENTE': 'Temperatura Ambiente',
    'REFRIGERADO': 'Refrigerado (0°C a 4°C)',
    'CONGELADO': 'Congelado (-18°C)',
    'CONSUMO_INMEDIATO': 'Consumo Inmediato / Caliente',
    'CONSERVACION_ESPECIAL': 'Conservación Especial',
}


def _puede_ver_kpis_receptor(user):
    if not user.is_authenticated:
        return False
    if hasattr(user, 'donante') and not user.is_superuser:
        return False
    if hasattr(user, 'receptor') or user.groups.filter(name__iexact='receptor').exists():
        return True
    if getattr(user, 'rol', '').lower() == 'receptor' or user.is_superuser or user.is_staff:
        return True
    return user.obtener_mi_historial_receptor().exists()


@login_required
def dashboard_kpis_receptor(request):
    if not _puede_ver_kpis_receptor(request.user):
        return render(request, 'users/dashboardKpisReceptor.html', {
            'estados_disponibles': [],
            'sin_permiso': True,
        })

    estados_hist = list(
        request.user.obtener_mi_historial_receptor()
        .values_list('estado', flat=True)
        .distinct()
    )
    estados_disp = list(
        request.user.obtener_donaciones_para_receptor()
        .values_list('estado', flat=True)
        .distinct()
    )
    estados = [e for e in dict.fromkeys(estados_hist + estados_disp) if e]

    return render(request, 'users/dashboardKpisReceptor.html', {
        'estados_disponibles': estados,
        'sin_permiso': False,
    })


@login_required
def api_kpis_receptor(request):
    if not _puede_ver_kpis_receptor(request.user):
        return JsonResponse({'error': 'Acceso solo para receptores'}, status=403)

    hoy = timezone.localdate()
    periodo = request.GET.get('periodo', '30')
    estado = request.GET.get('estado', 'ALL')
    unidad = request.GET.get('unidad', 'ALL')
    modo_urgencia = request.GET.get('urgencia', 'registro')

    # Base: historial aceptado/gestionado por este receptor
    qs_aceptadas = request.user.obtener_mi_historial_receptor()
    qs_disponibles = request.user.obtener_donaciones_para_receptor()

    if estado in ('Pendiente', 'Recibido', 'Activa'):
        qs = qs_disponibles.filter(estado=estado)
    elif estado != 'ALL':
        qs = qs_aceptadas.filter(estado=estado)
    else:
        qs = qs_aceptadas

    if periodo != 'ALL' and periodo.isdigit():
        fecha_inicio = hoy - timedelta(days=int(periodo))
        qs = qs.filter(fecha_registro__date__gte=fecha_inicio)

    if unidad != 'ALL':
        qs = qs.filter(
            Q(alimento__unidad_medida=unidad) | Q(cantidad__icontains=unidad)
        )

    mapa_clasificacion = dict(Alimento.CLASIFICACION_CHOICES)
    estados_aceptados_ok = {'Aceptado', 'Reservado', 'Reservada', 'Entregada'}

    total = 0
    aceptadas_count = 0
    volumen_total = 0.0
    frio_count = 0
    raciones_atendidas = 0.0
    raciones_potenciales = 0.0
    caducados_count = 0

    cat_conteo = Counter()
    cat_volumen = defaultdict(float)
    entrega_conteo = Counter()
    conservacion_conteo = Counter()
    urgencia_buckets = [0, 0, 0, 0]  # [0-1d, 2-3d, 4-7d, +7d]

    for d in qs:
        total += 1
        if d.estado in estados_aceptados_ok:
            aceptadas_count += 1

        clave_cat = d.alimento.clasificacion if d.alimento_id else 'OTRO'
        nombre_cat = mapa_clasificacion.get(clave_cat, 'Otro')
        cat_conteo[nombre_cat] += 1

        peso_item = _a_float(d.peso_kg)
        if peso_item == 0 and d.alimento_id:
            peso_item = _a_float(d.alimento.cantidad)
        volumen_total += peso_item
        cat_volumen[nombre_cat] += peso_item

        if d.alimento_id:
            personas = _a_float(getattr(d.alimento, 'personas_por_pieza', 0))
            cant = _a_float(getattr(d.alimento, 'cantidad', 0))
            raciones_item = personas * cant
            raciones_potenciales += raciones_item
            if d.estado in estados_aceptados_ok:
                raciones_atendidas += raciones_item

        clave_ent = (d.metodo_envio or 'A_CONVENIR').strip()
        entrega_conteo[ETIQUETAS_ENTREGA.get(clave_ent, clave_ent or 'Lo acordamos')] += 1

        clave_cons = (d.tipo_conservacion or '').strip()
        requiere_frio = bool(
            d.requiere_refrigeracion
            or clave_cons in ('REFRIGERADO', 'CONGELADO')
            or (d.alimento_id and d.alimento.requiere_refrigeracion)
        )
        if requiere_frio:
            frio_count += 1

        etiqueta_cons = (
            ETIQUETAS_CONSERVACION.get(clave_cons, clave_cons)
            if clave_cons
            else ('Refrigerado (0°C a 4°C)' if requiere_frio else 'Temperatura Ambiente')
        )
        conservacion_conteo[etiqueta_cons] += 1

        fecha_cad = d.fecha_caducidad or (d.alimento.fecha_caducidad if d.alimento_id else None)
        if fecha_cad:
            ref = timezone.localtime(d.fecha_registro).date() if modo_urgencia == 'registro' else hoy
            dias = (fecha_cad - ref).days
            if dias < 0:
                caducados_count += 1
            elif dias <= 1:
                urgencia_buckets[0] += 1
            elif dias <= 3:
                urgencia_buckets[1] += 1
            elif dias <= 7:
                urgencia_buckets[2] += 1
            else:
                urgencia_buckets[3] += 1

    cat_dona_ord = cat_conteo.most_common()
    cat_vol_ord = sorted(cat_volumen.items(), key=lambda x: x[1], reverse=True)
    entrega_ord = entrega_conteo.most_common()
    cons_ord = conservacion_conteo.most_common()

    disponibles_ahora = qs_disponibles.count()
    urgentes = urgencia_buckets[0]
    urgentes_pct = round((urgentes / total) * 100, 1) if total else 0
    frio_pct = round((frio_count / total) * 100, 1) if total else 0
    tasa_efectiva = round((aceptadas_count / total) * 100, 1) if total else 0
    promedio_lote = round(volumen_total / total, 1) if total else 0

    return JsonResponse({
        'resumen': {
            'total': total,
            'disponibles_ahora': disponibles_ahora,
            'volumen': round(volumen_total, 2),
            'promedio_lote': promedio_lote,
            'tasa_aprovechamiento': tasa_efectiva,
            'urgentes': urgentes,
            'urgentes_pct': urgentes_pct,
            'frio_pct': frio_pct,
            'frio_count': frio_count,
            'raciones_ayudadas': int(round(raciones_atendidas)),
            'raciones_potenciales': int(round(raciones_potenciales)),
            'caducados_count': caducados_count,
        },
        'categorias_dona': {
            'labels': [k for k, _ in cat_dona_ord],
            'values': [v for _, v in cat_dona_ord],
        },
        'categorias_volumen': {
            'labels': [k for k, _ in cat_vol_ord],
            'values': [round(v, 2) for _, v in cat_vol_ord],
        },
        'urgencia': {
            'labels': ['Hoy / Mañana (0-1d)', '2 a 3 días', '4 a 7 días', 'Más de 1 semana'],
            'values': urgencia_buckets,
        },
        'entrega': {
            'labels': [k for k, _ in entrega_ord],
            'values': [v for _, v in entrega_ord],
        },
        'conservacion': {
            'labels': [k for k, _ in cons_ord],
            'values': [v for _, v in cons_ord],
        },
    })