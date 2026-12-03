# Generador formal de libros de Excel (.xlsx) estructurados para gestión de base de datos
# Aplica POO con herencia: GeneradorExcelBase -> ExcelDonante / ExcelReceptor
import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


# Paleta ejecutiva monocromática HAMBRE CERO (Negro, Blanco y Grises — sin azul)
HEX_PRIMARIO_OSC = '111111'
HEX_PRIMARIO = '333333'
HEX_SUBTLE = 'E5E5E5'
HEX_ZEBRA = 'F5F5F5'
HEX_BORDE = 'CCCCCC'
HEX_TEXTO = '111111'
HEX_GRIS = '555555'
HEX_BLANCO = 'FFFFFF'

# Tonos neutros de gris para estados (estrictamente Negro-Blanco-Gris)
HEX_OK_BG = 'EAEAEA'
HEX_OK_TXT = '111111'
HEX_WARN_BG = 'F2F2F2'
HEX_WARN_TXT = '333333'
HEX_ERR_BG = 'DDDDDD'
HEX_ERR_TXT = '111111'


# Esquema normalizado de las 27 columnas (base de datos + diccionario de datos)
ESQUEMA_COLUMNAS_BD = [
    ('id_donacion', 'INTEGER (PK)', 'NO', 'Identificador único de la donación en base de datos.'),
    ('folio', 'VARCHAR(12)', 'NO', 'Folio legible con formato #000.'),
    ('fecha_registro_iso', 'DATETIME', 'NO', 'Fecha y hora de registro en formato ISO (YYYY-MM-DD HH:MM).'),
    ('estado', 'VARCHAR(30)', 'NO', 'Estado operativo actual (Recibido, Reservado, Aceptado, Entregada, Rechazado).'),
    ('categoria_alimento', 'VARCHAR(60)', 'SÍ', 'Clasificación del alimento registrado.'),
    ('nombre_alimento', 'VARCHAR(150)', 'NO', 'Descripción o nombre del producto alimentario.'),
    ('tipo_conservacion', 'VARCHAR(40)', 'SÍ', 'Condición de conservación (Ambiente, Refrigerado, Congelado).'),
    ('requiere_refrigeracion', 'BOOLEAN (SI/NO)', 'NO', 'Indica si el producto requiere cadena de frío.'),
    ('cantidad_texto', 'VARCHAR(60)', 'NO', 'Cantidad legible capturada por el donante (ej. 15 Kg).'),
    ('cantidad_numerica', 'DECIMAL(10,2)', 'SÍ', 'Valor numérico de la cantidad para agregaciones.'),
    ('unidad_medida', 'VARCHAR(30)', 'SÍ', 'Unidad de medida normalizada (Kg, Piezas, Cajas, Litros).'),
    ('peso_kg', 'DECIMAL(10,2)', 'NO', 'Peso estimado o real en kilogramos (sumable).'),
    ('fecha_caducidad', 'DATE', 'SÍ', 'Fecha límite de consumo seguro (YYYY-MM-DD).'),
    ('dias_para_caducar', 'INTEGER', 'SÍ', 'Días restantes respecto a la fecha de exportación (negativo = vencido).'),
    ('donante_id', 'INTEGER (FK)', 'SÍ', 'ID del usuario donante propietario del registro.'),
    ('donante_nombre', 'VARCHAR(150)', 'NO', 'Nombre del establecimiento o razón social del donante.'),
    ('donante_telefono', 'VARCHAR(20)', 'SÍ', 'Teléfono de contacto validado del donante.'),
    ('direccion_entrega', 'VARCHAR(255)', 'SÍ', 'Dirección física para recolección o entrega.'),
    ('metodo_envio', 'VARCHAR(40)', 'SÍ', 'Modalidad logística acordada para la entrega.'),
    ('fecha_entrega_preferida', 'DATE', 'SÍ', 'Fecha preferida sugerida para la entrega (YYYY-MM-DD).'),
    ('horario_recoleccion', 'VARCHAR(30)', 'SÍ', 'Ventana horaria de recolección (HH:MM - HH:MM).'),
    ('receptor_id', 'INTEGER (FK)', 'SÍ', 'ID del usuario receptor asignado (vacío si está pendiente).'),
    ('receptor_nombre', 'VARCHAR(150)', 'SÍ', 'Nombre de la organización receptora asignada.'),
    ('fecha_recepcion_iso', 'DATETIME', 'SÍ', 'Fecha y hora en que el receptor gestionó la entrega.'),
    ('declaracion_higiene', 'BOOLEAN (SI/NO)', 'NO', 'Confirmación de responsabilidad sanitaria e higiene.'),
    ('notas_entrega', 'TEXT', 'SÍ', 'Indicaciones logísticas adicionales del donante.'),
    ('feedback_receptor', 'TEXT', 'SÍ', 'Comentarios o observaciones registradas por el receptor.'),
]


class GeneradorExcelBase:
    """
    Clase base POO para construir libros de Excel (.xlsx) institucionales de HAMBRE CERO
    con 3 hojas: Resumen_Ejecutivo, Base_Datos_Donaciones y Diccionario_Datos.
    """
    prefijo_folio = 'HC-XLS'
    titulo_documento = 'INFORME ESTRUCTURADO DE DONACIONES'
    etiqueta_rol = 'Usuario'

    def __init__(self):
        self.borde_fino = Border(
            left=Side(style='thin', color=HEX_BORDE),
            right=Side(style='thin', color=HEX_BORDE),
            top=Side(style='thin', color=HEX_BORDE),
            bottom=Side(style='thin', color=HEX_BORDE),
        )
        self.fill_banner = PatternFill('solid', fgColor=HEX_PRIMARIO_OSC)
        self.fill_header = PatternFill('solid', fgColor=HEX_PRIMARIO_OSC)
        self.fill_subtitulo = PatternFill('solid', fgColor=HEX_PRIMARIO)
        self.fill_subtle = PatternFill('solid', fgColor=HEX_SUBTLE)
        self.fill_zebra = PatternFill('solid', fgColor=HEX_ZEBRA)
        self.fill_blanco = PatternFill('solid', fgColor=HEX_BLANCO)

    @staticmethod
    def etiqueta_periodo(periodo):
        if periodo == 'dia':
            return 'Último día (24 horas)'
        if periodo == 'semana':
            return 'Últimos 7 días (semanal)'
        return 'Historial completo'

    def obtener_datos_titular(self, usuario):
        """Sobrescrito por las subclases para extraer nombre/organización, teléfono y dirección."""
        return {
            'entidad': usuario.username,
            'responsable': usuario.username,
            'correo': usuario.email or 'No registrado',
            'telefono': getattr(usuario, 'telefono', '') or 'No registrado',
            'direccion': getattr(usuario, 'direccion', '') or 'No registrada',
        }

    def _extraer_fila_bd(self, donacion, hoy):
        """Extrae una fila normalizada de 27 campos lista para gestión de base de datos."""
        alimento = getattr(donacion, 'alimento', None)
        fecha_reg = (
            timezone.localtime(donacion.fecha_registro).strftime('%Y-%m-%d %H:%M')
            if donacion.fecha_registro
            else ''
        )
        fecha_cad = donacion.fecha_caducidad or (alimento.fecha_caducidad if alimento else None)
        fecha_cad_iso = fecha_cad.strftime('%Y-%m-%d') if fecha_cad else ''
        dias_cad = (fecha_cad - hoy).days if fecha_cad else ''

        categoria = ''
        if alimento:
            if hasattr(alimento, 'get_clasificacion_display'):
                categoria = alimento.get_clasificacion_display() or ''
            else:
                categoria = getattr(alimento, 'clasificacion', '') or ''

        conservacion = (
            getattr(donacion, 'tipo_conservacion', '')
            or (donacion.get_tipo_display() if hasattr(donacion, 'get_tipo_display') else '')
        )
        req_frio = bool(
            getattr(donacion, 'requiere_refrigeracion', False)
            or (alimento and getattr(alimento, 'requiere_refrigeracion', False))
        )

        cant_num = None
        if alimento and getattr(alimento, 'cantidad', None) is not None:
            try:
                cant_num = float(alimento.cantidad)
            except (TypeError, ValueError):
                cant_num = None

        unidad = getattr(alimento, 'unidad_medida', '') if alimento else ''
        peso_kg = float(donacion.peso_kg or 0)

        donante_usr = getattr(donacion, 'usuario_donante', None)
        donante_perfil = getattr(donacion, 'donante', None)
        donante_nombre = (
            donacion.nombre_donante
            or (donante_perfil.nombre_local if donante_perfil and donante_perfil.nombre_local else '')
            or (donante_usr.username if donante_usr else 'Donante')
        )

        receptor_usr = getattr(donacion, 'usuario_receptor', None)
        receptor_nombre = ''
        if receptor_usr:
            rec_obj = getattr(receptor_usr, 'receptor', None)
            receptor_nombre = (
                rec_obj.nombre_org
                if rec_obj and getattr(rec_obj, 'nombre_org', '')
                else receptor_usr.username
            )

        fecha_entrega = getattr(donacion, 'fecha_entrega', None)
        fecha_entrega_iso = fecha_entrega.strftime('%Y-%m-%d') if fecha_entrega else ''

        h_desde = getattr(donacion, 'hora_desde', None)
        h_hasta = getattr(donacion, 'hora_hasta', None)
        if h_desde and h_hasta:
            horario = f"{h_desde.strftime('%H:%M')} - {h_hasta.strftime('%H:%M')}"
        elif h_desde:
            horario = h_desde.strftime('%H:%M')
        else:
            horario = ''

        fecha_rec = getattr(donacion, 'fecha_recepcion', None)
        fecha_rec_iso = (
            timezone.localtime(fecha_rec).strftime('%Y-%m-%d %H:%M')
            if fecha_rec
            else ''
        )

        return [
            donacion.id,
            f"#{donacion.id:03d}",
            fecha_reg,
            donacion.estado or '',
            categoria,
            alimento.nombre if alimento else 'Alimento',
            conservacion,
            'SI' if req_frio else 'NO',
            donacion.cantidad or '',
            cant_num,
            unidad,
            peso_kg,
            fecha_cad_iso,
            dias_cad,
            donante_usr.pk if donante_usr else '',
            donante_nombre,
            getattr(donacion, 'telefono_contacto', '') or '',
            getattr(donacion, 'direccion_entrega', '') or '',
            getattr(donacion, 'metodo_envio', '') or '',
            fecha_entrega_iso,
            horario,
            receptor_usr.pk if receptor_usr else '',
            receptor_nombre,
            fecha_rec_iso,
            'SI' if getattr(donacion, 'declaracion_aceptada', False) else 'NO',
            getattr(donacion, 'notas_entrega', '') or '',
            getattr(donacion, 'feedback', '') or '',
        ]

    def _estilo_estado(self, estado):
        if estado in ('Aceptado', 'Entregada', 'Recibido'):
            return PatternFill('solid', fgColor=HEX_OK_BG), Font(name='Calibri', size=10, bold=True, color=HEX_OK_TXT)
        if estado in ('Rechazado', 'Cancelada'):
            return PatternFill('solid', fgColor=HEX_ERR_BG), Font(name='Calibri', size=10, bold=True, color=HEX_ERR_TXT)
        return PatternFill('solid', fgColor=HEX_WARN_BG), Font(name='Calibri', size=10, bold=True, color=HEX_WARN_TXT)

    def _autoajustar_columnas(self, ws, min_w=11, max_w=42):
        for col_idx in range(1, ws.max_column + 1):
            letra = get_column_letter(col_idx)
            largo_max = min_w
            for row_idx in range(1, ws.max_row + 1):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val is None or str(val).startswith('='):
                    continue
                largo = len(str(val))
                if largo + 3 > largo_max:
                    largo_max = largo + 3
            ws.column_dimensions[letra].width = min(largo_max, max_w)

    def _construir_hoja_resumen(self, wb, folio, fecha_emision, periodo, datos_titular, total_filas):
        ws = wb.active
        ws.title = 'Resumen_Ejecutivo'
        ws.views.sheetView[0].showGridLines = True

        # Encabezado institucional
        ws.merge_cells('A1:F1')
        ws['A1'] = 'HAMBRE CERO — SISTEMA DE GESTIÓN DE RECURSOS ALIMENTARIOS'
        ws['A1'].fill = self.fill_banner
        ws['A1'].font = Font(name='Calibri', size=14, bold=True, color=HEX_BLANCO)
        ws['A1'].alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[1].height = 30

        ws.merge_cells('A2:F2')
        ws['A2'] = f"{self.titulo_documento} · FOLIO: {folio}"
        ws['A2'].fill = self.fill_subtitulo
        ws['A2'].font = Font(name='Calibri', size=10.5, bold=True, color=HEX_BLANCO)
        ws['A2'].alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[2].height = 22

        # Sección 1: Metadatos del reporte y del titular
        ws.merge_cells('A4:F4')
        ws['A4'] = '1. METADATOS DEL DOCUMENTO Y TITULAR'
        ws['A4'].fill = self.fill_subtle
        ws['A4'].font = Font(name='Calibri', size=10.5, bold=True, color=HEX_PRIMARIO_OSC)
        ws['A4'].alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[4].height = 22

        metadatos = [
            ('Folio del Informe:', folio, 'Fecha de Emisión:', fecha_emision),
            ('Rol del Exportador:', self.etiqueta_rol, 'Periodo Exportado:', self.etiqueta_periodo(periodo)),
            ('Entidad / Razón Social:', datos_titular['entidad'], 'Usuario Responsable:', datos_titular['responsable']),
            ('Correo Electrónico:', datos_titular['correo'], 'Teléfono:', datos_titular['telefono']),
            ('Dirección Registrada:', datos_titular['direccion'], 'Total de Columnas BD:', len(ESQUEMA_COLUMNAS_BD)),
        ]
        for idx, (k1, v1, k2, v2) in enumerate(metadatos, start=5):
            ws.row_dimensions[idx].height = 20
            ws.cell(idx, 1, k1).font = Font(name='Calibri', size=10, bold=True, color=HEX_GRIS)
            ws.merge_cells(start_row=idx, start_column=2, end_row=idx, end_column=3)
            ws.cell(idx, 2, v1).font = Font(name='Calibri', size=10, bold=True, color=HEX_TEXTO)
            ws.cell(idx, 4, k2).font = Font(name='Calibri', size=10, bold=True, color=HEX_GRIS)
            ws.merge_cells(start_row=idx, start_column=5, end_row=idx, end_column=6)
            ws.cell(idx, 5, v2).font = Font(name='Calibri', size=10, color=HEX_TEXTO)
            for col in range(1, 7):
                c = ws.cell(idx, col)
                c.border = self.borde_fino
                c.fill = self.fill_zebra if idx % 2 == 1 else self.fill_blanco
                c.alignment = Alignment(vertical='center', wrap_text=True)

        # Sección 2: Indicadores KPI con fórmulas dinámicas enlazadas a Base_Datos_Donaciones
        ultima_fila_bd = max(total_filas + 1, 2)
        ws.merge_cells('A11:F11')
        ws['A11'] = '2. INDICADORES CLAVE (FÓRMULAS DINÁMICAS ENLAZADAS A BASE DE DATOS)'
        ws['A11'].fill = self.fill_subtle
        ws['A11'].font = Font(name='Calibri', size=10.5, bold=True, color=HEX_PRIMARIO_OSC)
        ws['A11'].alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[11].height = 22

        enc_kpi = ['Indicador', 'Valor', 'Unidad / Tipo', 'Descripción']
        ws.merge_cells('D12:F12')
        for col, txt in zip([1, 2, 3, 4], enc_kpi):
            celda = ws.cell(12, col, txt)
            celda.fill = self.fill_header
            celda.font = Font(name='Calibri', size=10, bold=True, color=HEX_BLANCO)
            celda.alignment = Alignment(horizontal='center' if col in (2, 3) else 'left', vertical='center')
        for col in range(1, 7):
            ws.cell(12, col).border = self.borde_fino
            if col > 4:
                ws.cell(12, col).fill = self.fill_header
        ws.row_dimensions[12].height = 22

        kpis = [
            (
                'Total de Donaciones Registradas',
                f"=COUNTA(Base_Datos_Donaciones!A2:A{ultima_fila_bd})" if total_filas > 0 else 0,
                'Registros',
                'Cantidad total de registros incluidos en la hoja Base_Datos_Donaciones.',
                '#,##0',
            ),
            (
                'Peso Total Acumulado',
                f"=SUM(Base_Datos_Donaciones!L2:L{ultima_fila_bd})" if total_filas > 0 else 0,
                'KG',
                'Suma total de kilogramos registrados en el periodo exportado.',
                '#,##0.00',
            ),
            (
                'Peso Promedio por Donación',
                f"=IFERROR(AVERAGE(Base_Datos_Donaciones!L2:L{ultima_fila_bd}),0)" if total_filas > 0 else 0,
                'KG / Lote',
                'Promedio de kilogramos por entrega alimentaria.',
                '#,##0.00',
            ),
            (
                'Donaciones con Cadena de Frío',
                f'=COUNTIF(Base_Datos_Donaciones!H2:H{ultima_fila_bd},"SI")' if total_filas > 0 else 0,
                'Registros',
                'Productos que requieren refrigeración o congelación.',
                '#,##0',
            ),
            (
                'Declaración de Higiene Aceptada',
                f'=COUNTIF(Base_Datos_Donaciones!Y2:Y{ultima_fila_bd},"SI")' if total_filas > 0 else 0,
                'Registros',
                'Entregas que cuentan con certificación sanitaria del donante.',
                '#,##0',
            ),
        ]
        for idx, (nombre, formula, unidad, desc, num_fmt) in enumerate(kpis, start=13):
            ws.row_dimensions[idx].height = 21
            ws.merge_cells(start_row=idx, start_column=4, end_row=idx, end_column=6)
            ws.cell(idx, 1, nombre).font = Font(name='Calibri', size=10, bold=True, color=HEX_TEXTO)
            c_val = ws.cell(idx, 2, formula)
            c_val.font = Font(name='Calibri', size=11, bold=True, color=HEX_PRIMARIO_OSC)
            c_val.alignment = Alignment(horizontal='right', vertical='center')
            c_val.number_format = num_fmt
            c_uni = ws.cell(idx, 3, unidad)
            c_uni.font = Font(name='Calibri', size=9.5, color=HEX_GRIS)
            c_uni.alignment = Alignment(horizontal='center', vertical='center')
            ws.cell(idx, 4, desc).font = Font(name='Calibri', size=9.5, color=HEX_GRIS)
            for col in range(1, 7):
                cel = ws.cell(idx, col)
                cel.border = self.borde_fino
                cel.fill = self.fill_zebra if idx % 2 == 1 else self.fill_blanco

        # Sección 3: Desglose dinámico por estado
        ws.merge_cells('A19:F19')
        ws['A19'] = '3. DISTRIBUCIÓN POR ESTADO DE DONACIÓN'
        ws['A19'].fill = self.fill_subtle
        ws['A19'].font = Font(name='Calibri', size=10.5, bold=True, color=HEX_PRIMARIO_OSC)
        ws['A19'].alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[19].height = 22

        ws.merge_cells('D20:F20')
        for col, txt in zip([1, 2, 3, 4], ['Estado', 'Cantidad', 'Porcentaje', 'Peso Asociado (KG)']):
            cel = ws.cell(20, col, txt)
            cel.fill = self.fill_header
            cel.font = Font(name='Calibri', size=10, bold=True, color=HEX_BLANCO)
            cel.alignment = Alignment(horizontal='center' if col > 1 else 'left', vertical='center')
        for col in range(1, 7):
            ws.cell(20, col).border = self.borde_fino
            if col > 4:
                ws.cell(20, col).fill = self.fill_header
        ws.row_dimensions[20].height = 22

        estados = ['Aceptado', 'Entregada', 'Reservado', 'Recibido', 'Pendiente', 'Rechazado']
        for idx, est in enumerate(estados, start=21):
            ws.row_dimensions[idx].height = 20
            ws.merge_cells(start_row=idx, start_column=4, end_row=idx, end_column=6)
            c_est = ws.cell(idx, 1, est)
            fill_e, font_e = self._estilo_estado(est)
            c_est.fill = fill_e
            c_est.font = font_e
            c_cnt = ws.cell(
                idx,
                2,
                f'=COUNTIF(Base_Datos_Donaciones!D2:D{ultima_fila_bd},A{idx})' if total_filas > 0 else 0,
            )
            c_cnt.number_format = '#,##0'
            c_cnt.alignment = Alignment(horizontal='right', vertical='center')
            c_cnt.font = Font(name='Calibri', size=10, bold=True, color=HEX_TEXTO)

            c_pct = ws.cell(idx, 3, f'=IF($B$13>0,B{idx}/$B$13,0)')
            c_pct.number_format = '0.0%'
            c_pct.alignment = Alignment(horizontal='right', vertical='center')
            c_pct.font = Font(name='Calibri', size=10, color=HEX_GRIS)

            c_kg = ws.cell(
                idx,
                4,
                f'=SUMIF(Base_Datos_Donaciones!D2:D{ultima_fila_bd},A{idx},Base_Datos_Donaciones!L2:L{ultima_fila_bd})'
                if total_filas > 0
                else 0,
            )
            c_kg.number_format = '#,##0.00'
            c_kg.alignment = Alignment(horizontal='right', vertical='center')
            c_kg.font = Font(name='Calibri', size=10, color=HEX_TEXTO)

            for col in range(1, 7):
                ws.cell(idx, col).border = self.borde_fino
                if col > 1:
                    ws.cell(idx, col).fill = self.fill_zebra if idx % 2 == 1 else self.fill_blanco

        # Anchos óptimos de Resumen_Ejecutivo
        anchos_resumen = {'A': 30, 'B': 18, 'C': 16, 'D': 24, 'E': 18, 'F': 20}
        for col_letra, ancho in anchos_resumen.items():
            ws.column_dimensions[col_letra].width = ancho

        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    def _construir_hoja_base_datos(self, wb, donaciones, hoy):
        ws = wb.create_sheet(title='Base_Datos_Donaciones')
        ws.freeze_panes = 'A2'

        # Cabecera normalizada (fila 1)
        ws.row_dimensions[1].height = 26
        for col_idx, (nombre_col, _, _, _) in enumerate(ESQUEMA_COLUMNAS_BD, start=1):
            cel = ws.cell(1, col_idx, nombre_col)
            cel.fill = self.fill_header
            cel.font = Font(name='Calibri', size=10, bold=True, color=HEX_BLANCO)
            cel.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            cel.border = self.borde_fino

        # Filas de datos normalizadas
        for row_idx, don in enumerate(donaciones, start=2):
            ws.row_dimensions[row_idx].height = 20
            valores = self._extraer_fila_bd(don, hoy)
            fill_fila = self.fill_zebra if row_idx % 2 == 1 else self.fill_blanco
            for col_idx, val in enumerate(valores, start=1):
                cel = ws.cell(row_idx, col_idx, val)
                cel.border = self.borde_fino
                cel.fill = fill_fila
                cel.font = Font(name='Calibri', size=10, color=HEX_TEXTO)

                if col_idx in (1, 14, 15, 22):
                    cel.alignment = Alignment(horizontal='center', vertical='center')
                elif col_idx in (2, 3, 8, 11, 13, 20, 21, 24, 25):
                    cel.alignment = Alignment(horizontal='center', vertical='center')
                    if col_idx == 2:
                        cel.font = Font(name='Calibri', size=10, bold=True, color=HEX_PRIMARIO_OSC)
                elif col_idx in (10, 12):
                    cel.alignment = Alignment(horizontal='right', vertical='center')
                    cel.number_format = '#,##0.00'
                elif col_idx == 4:
                    fill_e, font_e = self._estilo_estado(str(val))
                    cel.fill = fill_e
                    cel.font = font_e
                    cel.alignment = Alignment(horizontal='center', vertical='center')
                else:
                    cel.alignment = Alignment(horizontal='left', vertical='center')

        # AutoFilter listo para filtrar y gestionar la base de datos en Excel
        ultima_col = get_column_letter(len(ESQUEMA_COLUMNAS_BD))
        ultima_fila = max(len(donaciones) + 1, 2)
        ws.auto_filter.ref = f"A1:{ultima_col}{ultima_fila}"
        self._autoajustar_columnas(ws, min_w=12, max_w=38)

        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    def _construir_hoja_diccionario(self, wb):
        ws = wb.create_sheet(title='Diccionario_Datos')
        ws.freeze_panes = 'A2'

        cabeceras = ['#', 'Campo (Columna)', 'Tipo de Dato (BD / SQL)', 'Permite Nulo', 'Descripción Funcional']
        ws.row_dimensions[1].height = 24
        for col_idx, txt in enumerate(cabeceras, start=1):
            cel = ws.cell(1, col_idx, txt)
            cel.fill = self.fill_header
            cel.font = Font(name='Calibri', size=10, bold=True, color=HEX_BLANCO)
            cel.alignment = Alignment(horizontal='center' if col_idx in (1, 4) else 'left', vertical='center')
            cel.border = self.borde_fino

        for idx, (campo, tipo_sql, nulo, desc) in enumerate(ESQUEMA_COLUMNAS_BD, start=2):
            ws.row_dimensions[idx].height = 20
            fill_f = self.fill_zebra if idx % 2 == 1 else self.fill_blanco
            fila = [idx - 1, campo, tipo_sql, nulo, desc]
            for col_idx, val in enumerate(fila, start=1):
                cel = ws.cell(idx, col_idx, val)
                cel.fill = fill_f
                cel.border = self.borde_fino
                cel.font = Font(
                    name='Calibri',
                    size=10,
                    bold=(col_idx == 2),
                    color=HEX_PRIMARIO_OSC if col_idx == 2 else HEX_TEXTO,
                )
                cel.alignment = Alignment(
                    horizontal='center' if col_idx in (1, 4) else 'left',
                    vertical='center',
                )

        ws.column_dimensions['A'].width = 6
        ws.column_dimensions['B'].width = 26
        ws.column_dimensions['C'].width = 22
        ws.column_dimensions['D'].width = 14
        ws.column_dimensions['E'].width = 66

    def generar(self, usuario, donaciones, periodo='todas'):
        ahora = timezone.localtime(timezone.now())
        hoy = ahora.date()
        fecha_emision = ahora.strftime('%d/%m/%Y %H:%M')
        folio = f"{self.prefijo_folio}-{ahora.strftime('%Y%m%d')}-{usuario.pk:03d}"
        lista_donaciones = list(donaciones)
        datos_titular = self.obtener_datos_titular(usuario)

        wb = Workbook()
        self._construir_hoja_resumen(wb, folio, fecha_emision, periodo, datos_titular, len(lista_donaciones))
        self._construir_hoja_base_datos(wb, lista_donaciones, hoy)
        self._construir_hoja_diccionario(wb)

        salida = io.BytesIO()
        wb.save(salida)
        return salida.getvalue()


class ExcelDonante(GeneradorExcelBase):
    """Generador de libro Excel oficial para cuentas con rol Donante."""
    prefijo_folio = 'HC-XLS-DON'
    titulo_documento = 'INFORME Y BASE DE DATOS DE DONACIONES (DONANTE)'
    etiqueta_rol = 'Donante'

    def obtener_datos_titular(self, usuario):
        perfil = getattr(usuario, 'donante', usuario)
        return {
            'entidad': getattr(perfil, 'nombre_local', '') or usuario.username,
            'responsable': usuario.username,
            'correo': usuario.email or 'No registrado',
            'telefono': getattr(perfil, 'telefono', '') or 'No registrado',
            'direccion': getattr(perfil, 'direccion', '') or 'No registrada',
        }


class ExcelReceptor(GeneradorExcelBase):
    """Generador de libro Excel oficial para cuentas con rol Receptor."""
    prefijo_folio = 'HC-XLS-REC'
    titulo_documento = 'INFORME Y BASE DE DATOS DE GESTIÓN (RECEPTOR)'
    etiqueta_rol = 'Receptor'

    def obtener_datos_titular(self, usuario):
        perfil = getattr(usuario, 'receptor', usuario)
        return {
            'entidad': getattr(perfil, 'nombre_org', '') or usuario.username,
            'responsable': usuario.username,
            'correo': usuario.email or 'No registrado',
            'telefono': getattr(perfil, 'telefono', '') or 'No registrado',
            'direccion': getattr(perfil, 'direccion', '') or 'No registrada',
        }


def generar_excel_donante(usuario, donaciones, periodo='todas'):
    """Atajo para generar el libro Excel (.xlsx) formal para un Donante."""
    return ExcelDonante().generar(usuario, donaciones, periodo=periodo)


def generar_excel_receptor(usuario, donaciones, periodo='todas'):
    """Atajo para generar el libro Excel (.xlsx) formal para un Receptor."""
    return ExcelReceptor().generar(usuario, donaciones, periodo=periodo)
