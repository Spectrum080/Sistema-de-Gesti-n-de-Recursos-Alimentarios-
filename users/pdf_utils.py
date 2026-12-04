# Generador optimizado de documentos PDF desde plantillas HTML/CSS (xhtml2pdf)
# Aplica POO con herencia: GeneradorPDFBase -> ReciboPDFDonante / InformePDFReceptor
import base64
import io
import os
from functools import lru_cache

import qrcode
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont
from xhtml2pdf import pisa


# ---------------------------------------------------------------------------
# Utilidades de fuentes, curvas Bézier y activos visuales (en caché)
# ---------------------------------------------------------------------------

def _cargar_fuente(tamano, negrita=True):
    """Carga una fuente TrueType del sistema con respaldo seguro si no existe."""
    candidatas = (
        ['arialbd.ttf', 'segoeuib.ttf', 'calibrib.ttf', 'DejaVuSans-Bold.ttf']
        if negrita
        else ['arial.ttf', 'segoeui.ttf', 'calibri.ttf', 'DejaVuSans.ttf']
    )
    rutas_base = [
        r'C:\Windows\Fonts',
        '/usr/share/fonts/truetype/dejavu',
        '/System/Library/Fonts/Supplemental',
    ]
    for carpeta in rutas_base:
        for nombre in candidatas:
            ruta = os.path.join(carpeta, nombre)
            if os.path.exists(ruta):
                try:
                    return ImageFont.truetype(ruta, tamano)
                except OSError:
                    continue
    return ImageFont.load_default()


def _imagen_a_data_uri(img, formato='PNG'):
    """Convierte una imagen Pillow en un Data URI base64 listo para incrustar en HTML."""
    buf = io.BytesIO()
    img.save(buf, format=formato, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode('ascii')
    mime = 'image/png' if formato.upper() == 'PNG' else 'image/jpeg'
    return f'data:{mime};base64,{b64}'


def _muestrear_bezier(puntos, pasos=28):
    """Evalúa una curva Bézier cúbica o cuadrática para trazos manuscritos suaves."""
    if len(puntos) == 3:
        p0, p1, p2 = puntos
        salida = []
        for i in range(pasos + 1):
            t = i / pasos
            u = 1.0 - t
            x = (u * u) * p0[0] + 2 * u * t * p1[0] + (t * t) * p2[0]
            y = (u * u) * p0[1] + 2 * u * t * p1[1] + (t * t) * p2[1]
            salida.append((x, y))
        return salida

    p0, p1, p2, p3 = puntos
    salida = []
    for i in range(pasos + 1):
        t = i / pasos
        u = 1.0 - t
        x = (
            (u ** 3) * p0[0]
            + 3 * (u ** 2) * t * p1[0]
            + 3 * u * (t ** 2) * p2[0]
            + (t ** 3) * p3[0]
        )
        y = (
            (u ** 3) * p0[1]
            + 3 * (u ** 2) * t * p1[1]
            + 3 * u * (t ** 2) * p2[1]
            + (t ** 3) * p3[1]
        )
        salida.append((x, y))
    return salida


def _dibujar_trazo_pluma(draw, segmentos, color, grosor=6):
    """Dibuja una secuencia de curvas Bézier con uniones redondeadas simulando tinta."""
    radio = max(1, grosor // 2)
    for seg in segmentos:
        pts = _muestrear_bezier(seg, pasos=32)
        draw.line(pts, fill=color, width=grosor, joint='curve')
        for x, y in (pts[0], pts[-1]):
            draw.ellipse((x - radio, y - radio, x + radio, y + radio), fill=color)


@lru_cache(maxsize=1)
def _obtener_logo_data_uri():
    """Carga y optimiza el logotipo oficial de HAMBRE CERO como Data URI."""
    candidatas = [
        (os.path.join(settings.BASE_DIR, 'users', 'static', 'users', 'img', 'logo_hambre_cero.png'), 'PNG'),
        (os.path.join(settings.BASE_DIR, 'users', 'static', 'users', 'img', 'logo.jpg'), 'JPEG'),
    ]
    for ruta_logo, fmt in candidatas:
        if os.path.exists(ruta_logo):
            try:
                with Image.open(ruta_logo) as img:
                    img_conv = img.convert('RGBA') if fmt == 'PNG' else img.convert('RGB')
                    img_conv.thumbnail((160, 160), Image.Resampling.LANCZOS)
                    return _imagen_a_data_uri(img_conv, formato=fmt)
            except OSError:
                continue

    # Respaldo minimalista si no existe logo.jpg
    img = Image.new('RGB', (120, 120), (59, 73, 206))
    draw = ImageDraw.Draw(img)
    fuente = _cargar_fuente(52, negrita=True)
    draw.text((22, 30), 'HC', fill=(255, 255, 255), font=fuente)
    return _imagen_a_data_uri(img, formato='PNG')


@lru_cache(maxsize=1)
def _obtener_ruta_marca_agua():
    """
    Genera y guarda en caché dentro del directorio static del proyecto una hoja
    tamaño Carta con la marca de agua diagonal 'HAMBRE CERO' en escala formal negro/gris.
    """
    carpeta_img = os.path.join(settings.BASE_DIR, 'users', 'static', 'users', 'img')
    os.makedirs(carpeta_img, exist_ok=True)
    ruta_salida = os.path.join(carpeta_img, 'pdf_watermark_hambrecero_bw.png')
    if os.path.exists(ruta_salida):
        return ruta_salida

    ancho, alto = 1224, 1584
    base = Image.new('RGBA', (ancho, alto), (255, 255, 255, 255))
    draw_base = ImageDraw.Draw(base)

    # Franja formal negro/gris en el borde superior e inferior de cada hoja
    draw_base.rectangle((0, 0, ancho, 14), fill=(20, 20, 20, 255))
    draw_base.rectangle((0, 14, ancho, 19), fill=(150, 150, 150, 255))
    draw_base.rectangle((0, alto - 10, ancho, alto), fill=(232, 232, 232, 255))

    # Acento geométrico muy sutil en gris neutro en la esquina superior derecha
    draw_base.polygon(
        [(ancho - 240, 14), (ancho, 14), (ancho, 160)],
        fill=(244, 244, 244, 255),
    )

    # Capa transparente para marca de agua diagonal repetida con baja opacidad
    capa_wm = Image.new('RGBA', (ancho, alto), (255, 255, 255, 0))
    fuente_grande = _cargar_fuente(112, negrita=True)
    fuente_sub = _cargar_fuente(28, negrita=True)

    bloque = Image.new('RGBA', (1100, 260), (255, 255, 255, 0))
    d_bloque = ImageDraw.Draw(bloque)
    texto_principal = 'HAMBRE CERO'
    texto_sec = 'SISTEMA DE GESTIÓN DE RECURSOS ALIMENTARIOS'

    bbox_p = d_bloque.textbbox((0, 0), texto_principal, font=fuente_grande)
    wp = bbox_p[2] - bbox_p[0]
    d_bloque.text(
        ((1100 - wp) // 2, 40),
        texto_principal,
        fill=(30, 30, 30, 17),
        font=fuente_grande,
    )

    bbox_s = d_bloque.textbbox((0, 0), texto_sec, font=fuente_sub)
    ws = bbox_s[2] - bbox_s[0]
    d_bloque.text(
        ((1100 - ws) // 2, 172),
        texto_sec,
        fill=(30, 30, 30, 15),
        font=fuente_sub,
    )

    rotado = bloque.rotate(33, expand=True, resample=Image.Resampling.BICUBIC)
    rx, ry = rotado.size
    capa_wm.alpha_composite(rotado, ((ancho - rx) // 2, (alto - ry) // 2))

    mini = bloque.resize((660, 156), Image.Resampling.LANCZOS).rotate(
        33, expand=True, resample=Image.Resampling.BICUBIC
    )
    mx, my = mini.size
    capa_wm.alpha_composite(mini, (40, 180))
    capa_wm.alpha_composite(mini, (ancho - mx - 40, alto - my - 180))

    final = Image.alpha_composite(base, capa_wm).convert('RGB')
    final.save(ruta_salida, format='PNG', optimize=True)
    return ruta_salida


@lru_cache(maxsize=4)
def _generar_firma_data_uri(estilo='institucional'):
    """
    Genera una firma manuscrita imaginaria de alta nitidez (3x supersampling)
    en tinta negra/grafito formal para HAMBRE CERO o el Responsable Receptor.
    """
    w, h = 660, 210
    img = Image.new('RGBA', (w, h), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)

    if estilo == 'institucional':
        tinta = (22, 22, 22, 245)
        trazos_principales = [
            [(58, 150), (78, 36), (112, 34), (116, 134)],
            [(116, 134), (124, 52), (160, 44), (168, 138)],
            [(168, 138), (186, 146), (206, 98), (222, 118)],
            [(222, 118), (242, 145), (264, 58), (288, 132)],
            [(288, 132), (308, 142), (326, 95), (344, 128)],
            [(344, 128), (366, 138), (392, 42), (402, 130)],
            [(402, 130), (420, 142), (446, 96), (468, 126)],
            [(468, 126), (492, 140), (522, 92), (558, 118)],
        ]
        rubrica = [
            [(96, 168), (260, 146), (440, 144), (586, 160)],
            [(210, 182), (330, 170), (470, 172)],
        ]
        _dibujar_trazo_pluma(draw, trazos_principales, tinta, grosor=7)
        _dibujar_trazo_pluma(draw, rubrica, (70, 70, 70, 215), grosor=4)
    else:
        tinta = (42, 42, 42, 240)
        trazos_receptor = [
            [(76, 148), (94, 42), (168, 34), (144, 96)],
            [(144, 96), (110, 108), (162, 118), (192, 142)],
            [(192, 142), (220, 96), (254, 94), (274, 132)],
            [(274, 132), (298, 144), (328, 72), (348, 132)],
            [(348, 132), (376, 142), (408, 92), (434, 128)],
            [(434, 128), (464, 142), (506, 86), (554, 122)],
        ]
        rubrica = [
            [(115, 166), (290, 152), (460, 152), (570, 142)],
        ]
        _dibujar_trazo_pluma(draw, trazos_receptor, tinta, grosor=7)
        _dibujar_trazo_pluma(draw, rubrica, (90, 90, 90, 200), grosor=4)

    img_final = img.resize((220, 70), Image.Resampling.LANCZOS)
    return _imagen_a_data_uri(img_final, formato='PNG')


@lru_cache(maxsize=1)
def _generar_sello_data_uri():
    """Genera un sello circular oficial de validación de HAMBRE CERO en negro/gris formal."""
    s = 360
    img = Image.new('RGBA', (s, s), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)
    negro = (30, 30, 30, 220)
    gris = (90, 90, 90, 165)

    draw.ellipse((14, 14, s - 14, s - 14), outline=negro, width=8)
    draw.ellipse((32, 32, s - 32, s - 32), outline=gris, width=3)

    draw.line((54, 128, s - 54, 128), fill=gris, width=3)
    draw.line((54, 232, s - 54, 232), fill=gris, width=3)

    f_top = _cargar_fuente(24, negrita=True)
    f_mid = _cargar_fuente(34, negrita=True)
    f_sub = _cargar_fuente(22, negrita=True)

    def _centrar(y, txt, font, fill=negro):
        bb = draw.textbbox((0, 0), txt, font=font)
        tw = bb[2] - bb[0]
        draw.text(((s - tw) // 2, y), txt, fill=fill, font=font)

    _centrar(76, 'VALIDADO', f_top)
    _centrar(144, 'HAMBRE', f_mid)
    _centrar(184, 'CERO', f_mid)
    _centrar(248, 'OFICIAL · MX', f_sub, fill=gris)

    img_final = img.resize((120, 120), Image.Resampling.LANCZOS)
    return _imagen_a_data_uri(img_final, formato='PNG')


def _generar_qr_data_uri(texto_qr):
    """Genera un código QR nítido de mayor tamaño que redirige a la descarga del PDF."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=7,
        border=2,
    )
    qr.add_data(texto_qr)
    qr.make(fit=True)
    img = qr.make_image(fill_color='#111111', back_color='#FFFFFF').convert('RGB')
    return _imagen_a_data_uri(img, formato='PNG')


# ---------------------------------------------------------------------------
# Jerarquía POO de Generadores PDF basados en HTML/CSS
# ---------------------------------------------------------------------------

class GeneradorPDFBase:
    """
    Clase base para generar documentos PDF institucionales a partir de plantillas
    HTML/CSS de Django usando xhtml2pdf, con marca de agua, logo, firmas y QR.
    """
    template_name = ''

    @staticmethod
    def etiqueta_periodo(periodo):
        if periodo == 'dia':
            return 'Último día (24 horas)'
        if periodo == 'semana':
            return 'Últimos 7 días (semanal)'
        return 'Historial completo'

    @staticmethod
    def formatear_peso(peso_kg):
        return f"{float(peso_kg or 0):,.1f} KG".replace('.0 KG', ' KG')

    @staticmethod
    def clase_estado(estado):
        if estado in ('Aceptado', 'Entregada', 'Recibido'):
            return 'badge-ok'
        if estado in ('Rechazado', 'Cancelada'):
            return 'badge-err'
        return 'badge-warn'

    def contexto_base(self, folio, fecha_emision, periodo, footer_doc_label, texto_qr):
        """Retorna los recursos institucionales comunes a cualquier documento PDF."""
        return {
            'folio': folio,
            'fecha_emision': fecha_emision,
            'periodo_label': self.etiqueta_periodo(periodo),
            'footer_doc_label': footer_doc_label,
            'watermark_path': _obtener_ruta_marca_agua(),
            'logo_data_uri': _obtener_logo_data_uri(),
            'seal_data_uri': _generar_sello_data_uri(),
            'firma_institucional_uri': _generar_firma_data_uri('institucional'),
            'qr_data_uri': _generar_qr_data_uri(texto_qr),
        }

    def renderizar_html(self, contexto):
        """Renderiza la plantilla HTML asociada con el contexto dado."""
        return render_to_string(self.template_name, contexto)

    def html_a_pdf_bytes(self, html):
        """Convierte el documento HTML/CSS en bytes PDF listos para HttpResponse."""
        salida = io.BytesIO()
        resultado = pisa.CreatePDF(
            src=html,
            dest=salida,
            encoding='utf-8',
        )
        if resultado.err:
            raise RuntimeError(
                f"Error al generar el PDF desde {self.template_name} (código {resultado.err})."
            )
        return salida.getvalue()


class ReciboPDFDonante(GeneradorPDFBase):
    """
    Plantilla HTML -> PDF de 'Recibo Oficial de Donación' para el rol Donante.
    Incluye membrete, carta de agradecimiento, ficha del donante, KPIs, desglose,
    marca de agua HAMBRE CERO, firma institucional, sello y QR de verificación.
    """
    template_name = 'users/pdf/recibo_donante.html'

    def construir_contexto(self, usuario, donaciones, periodo='todas', url_descarga=None):
        ahora = timezone.localtime(timezone.now())
        fecha_emision = ahora.strftime('%d/%m/%Y %H:%M')
        folio = f"HC-DON-{ahora.strftime('%Y%m%d')}-{usuario.pk:03d}"

        perfil = getattr(usuario, 'donante', usuario)
        razon_social = getattr(perfil, 'nombre_local', '') or usuario.username
        telefono = getattr(perfil, 'telefono', '') or 'No registrado'
        direccion = getattr(perfil, 'direccion', '') or 'No registrada'
        correo = usuario.email or 'No registrado'

        total_registros = len(donaciones)
        peso_total = sum(float(d.peso_kg or 0) for d in donaciones)
        total_aceptadas = sum(
            1 for d in donaciones if d.estado in ('Aceptado', 'Entregada', 'Recibido')
        )

        filas = []
        for d in donaciones:
            fecha_reg = (
                timezone.localtime(d.fecha_registro).strftime('%d/%m/%Y')
                if d.fecha_registro
                else 'N/A'
            )
            cad = (
                d.fecha_caducidad.strftime('%d/%m/%Y')
                if d.fecha_caducidad
                else (
                    d.alimento.fecha_caducidad.strftime('%d/%m/%Y')
                    if d.alimento and d.alimento.fecha_caducidad
                    else 'N/A'
                )
            )
            filas.append({
                'folio': f'#{d.id:03d}',
                'fecha': fecha_reg,
                'alimento': d.alimento.nombre if d.alimento else 'Alimento',
                'cantidad': d.cantidad or 'N/A',
                'caducidad': cad,
                'estado': d.estado,
                'badge_class': self.clase_estado(d.estado),
            })

        # El QR apunta directamente a la URL de descarga del mismo documento PDF
        texto_qr = url_descarga or f"http://127.0.0.1:8000/users/exportar-informe/?formato=pdf&periodo={periodo}"
        ctx = self.contexto_base(
            folio=folio,
            fecha_emision=fecha_emision,
            periodo=periodo,
            footer_doc_label=f"Recibo de Donación ({folio})",
            texto_qr=texto_qr,
        )
        ctx.update({
            'razon_social': razon_social,
            'telefono': telefono,
            'direccion': direccion,
            'correo': correo,
            'total_registros': total_registros,
            'peso_total_fmt': self.formatear_peso(peso_total),
            'total_aceptadas': total_aceptadas,
            'filas': filas,
            'url_descarga': texto_qr,
        })
        return ctx

    def generar(self, usuario, donaciones, periodo='todas', url_descarga=None):
        ctx = self.construir_contexto(usuario, list(donaciones), periodo=periodo, url_descarga=url_descarga)
        return self.html_a_pdf_bytes(self.renderizar_html(ctx))


class InformePDFReceptor(GeneradorPDFBase):
    """
    Plantilla HTML -> PDF de 'Informe y Recibo de Gestión de Donaciones' para Receptor.
    Incluye ficha de organización, métricas de impacto, tabla detallada, lista de
    verificación sanitaria, marca de agua HAMBRE CERO, doble firma imaginaria
    (Receptor + HAMBRE CERO), sello oficial y QR que redirige a la descarga del PDF.
    """
    template_name = 'users/pdf/informe_receptor.html'

    def construir_contexto(self, usuario, donaciones, periodo='todas', url_descarga=None):
        ahora = timezone.localtime(timezone.now())
        fecha_emision = ahora.strftime('%d/%m/%Y %H:%M')
        folio = f"HC-REC-{ahora.strftime('%Y%m%d')}-{usuario.pk:03d}"

        perfil = getattr(usuario, 'receptor', usuario)
        nombre_org = getattr(perfil, 'nombre_org', '') or usuario.username
        telefono = getattr(perfil, 'telefono', '') or 'No registrado'
        direccion = getattr(perfil, 'direccion', '') or 'No registrada'
        correo = usuario.email or 'No registrado'

        total_gestionadas = len(donaciones)
        aceptadas_list = [d for d in donaciones if d.estado in ('Aceptado', 'Entregada')]
        total_reservadas = sum(
            1 for d in donaciones if d.estado in ('Reservado', 'Reservada')
        )
        total_rechazadas = sum(
            1 for d in donaciones if d.estado in ('Rechazado', 'Cancelada')
        )
        peso_aceptado = sum(float(d.peso_kg or 0) for d in aceptadas_list)

        filas = []
        for d in donaciones:
            fecha_ref = d.fecha_recepcion or d.fecha_registro
            fecha_txt = (
                timezone.localtime(fecha_ref).strftime('%d/%m/%Y')
                if fecha_ref
                else 'N/A'
            )
            origen = (
                d.nombre_donante
                or (d.donante.nombre_local if d.donante and d.donante.nombre_local else None)
                or (d.usuario_donante.username if d.usuario_donante else 'Donante')
            )
            filas.append({
                'folio': f'#{d.id:03d}',
                'fecha': fecha_txt,
                'origen': origen,
                'alimento': d.alimento.nombre if d.alimento else 'Alimento',
                'cantidad': d.cantidad or 'N/A',
                'peso': f"{float(d.peso_kg or 0):g} kg",
                'estado': d.estado,
                'badge_class': self.clase_estado(d.estado),
            })

        # El QR apunta directamente a la URL de descarga del mismo documento PDF
        texto_qr = url_descarga or f"http://127.0.0.1:8000/users/exportar-informe/?formato=pdf&periodo={periodo}"
        ctx = self.contexto_base(
            folio=folio,
            fecha_emision=fecha_emision,
            periodo=periodo,
            footer_doc_label=f"Informe de Gestión Receptor ({folio})",
            texto_qr=texto_qr,
        )
        ctx.update({
            'nombre_org': nombre_org,
            'responsable': usuario.username,
            'telefono': telefono,
            'direccion': direccion,
            'correo': correo,
            'total_gestionadas': total_gestionadas,
            'total_aceptadas': len(aceptadas_list),
            'peso_aceptado_fmt': self.formatear_peso(peso_aceptado),
            'total_reservadas': total_reservadas,
            'total_rechazadas': total_rechazadas,
            'filas': filas,
            'firma_receptor_uri': _generar_firma_data_uri('receptor'),
            'url_descarga': texto_qr,
        })
        return ctx

    def generar(self, usuario, donaciones, periodo='todas', url_descarga=None):
        ctx = self.construir_contexto(usuario, list(donaciones), periodo=periodo, url_descarga=url_descarga)
        return self.html_a_pdf_bytes(self.renderizar_html(ctx))


def generar_pdf_donante(usuario, donaciones, periodo='todas', url_descarga=None):
    """Atajo para generar el Recibo de Donación en PDF para un Donante."""
    return ReciboPDFDonante().generar(usuario, list(donaciones), periodo=periodo, url_descarga=url_descarga)


def generar_pdf_receptor(usuario, donaciones, periodo='todas', url_descarga=None):
    """Atajo para generar el Informe y Recibo de Gestión en PDF para un Receptor."""
    return InformePDFReceptor().generar(usuario, list(donaciones), periodo=periodo, url_descarga=url_descarga)
