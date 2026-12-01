import io
import math
import re
from typing import List, Optional, Tuple
import qrcode
from PIL import Image, ImageDraw, ImageFont
from django.conf import settings
from apps.showcases.models import Showcase, ShowcaseSlot


def _get_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Intenta cargar fuentes TrueType del sistema con fallback seguro."""
    candidates = (
        ['arialbd.ttf', 'DejaVuSans-Bold.ttf', 'FreeSansBold.ttf', 'segoeuib.ttf']
        if bold else
        ['arial.ttf', 'DejaVuSans.ttf', 'FreeSans.ttf', 'segoeui.ttf']
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except IOError:
            continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def _get_slot_position_labels(slot: ShowcaseSlot, total_cols: int = 8) -> Tuple[str, str]:
    """
    Extrae la denominación legible de la posición (ej: 'POSICIÓN A-01', 'Fila A • Columna 1')
    a partir del código visible o de la numeración del slot.
    """
    code = getattr(slot, 'visible_code', '') or ''
    # Si viene formato tipo VIT-01-A01 o V1-B04 o A01
    parts = code.split('-')
    target = parts[-1].strip() if parts else code
    m = re.match(r'^([A-Za-z]+)0*(\d+)$', target)
    if m:
        row_letter = m.group(1).upper()
        col_num = int(m.group(2))
        return f"POSICIÓN {row_letter}-{col_num:02d}", f"Fila {row_letter} • Columna {col_num}"

    # Fallback usando slot_number y total_columns de la vitrina
    slot_num = getattr(slot, 'slot_number', 1)
    if total_cols and total_cols > 0:
        row_letter = chr(65 + ((slot_num - 1) // total_cols))
        col_num = ((slot_num - 1) % total_cols) + 1
        return f"POSICIÓN {row_letter}-{col_num:02d}", f"Fila {row_letter} • Columna {col_num}"

    return f"POSICIÓN #{slot_num}", f"Espacio {slot_num}"


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: str = "#94a3b8",
    dash: int = 14,
    space: int = 10,
    width: int = 2
):
    """Dibuja un rectángulo con líneas punteadas para guía de corte con tijeras."""
    # Línea horizontal superior e inferior
    x = x0
    while x < x1:
        draw.line([(x, y0), (min(x + dash, x1), y0)], fill=color, width=width)
        draw.line([(x, y1), (min(x + dash, x1), y1)], fill=color, width=width)
        x += dash + space

    # Línea vertical izquierda y derecha
    y = y0
    while y < y1:
        draw.line([(x0, y), (x0, min(y + dash, y1))], fill=color, width=width)
        draw.line([(x1, y), (x1, min(y + dash, y1))], fill=color, width=width)
        y += dash + space

    # Marcas de esquinas de corte (corner ticks)
    tick = 16
    draw.line([(x0 - 2, y0), (x0 + tick, y0)], fill=color, width=width + 1)
    draw.line([(x0, y0 - 2), (x0, y0 + tick)], fill=color, width=width + 1)
    draw.line([(x1 - tick, y0), (x1 + 2, y0)], fill=color, width=width + 1)
    draw.line([(x1, y0 - 2), (x1, y0 + tick)], fill=color, width=width + 1)
    draw.line([(x0 - 2, y1), (x0 + tick, y1)], fill=color, width=width + 1)
    draw.line([(x0, y1 - tick), (x0, y1 + 2)], fill=color, width=width + 1)
    draw.line([(x1 - tick, y1), (x1 + 2, y1)], fill=color, width=width + 1)
    draw.line([(x1, y1 - tick), (x1, y1 + 2)], fill=color, width=width + 1)


class QRGeneratorService:
    @classmethod
    def generate_slot_qr_image(
        cls,
        slot: ShowcaseSlot,
        base_url: Optional[str] = None,
        box_size: int = 10,
        border: int = 2
    ) -> io.BytesIO:
        """
        Genera una etiqueta visual individual con el código QR del slot.
        """
        target_url = slot.get_public_url()

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=box_size,
            border=border
        )
        qr.add_data(target_url)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white").convert('RGB')

        qr_w, qr_h = qr_img.size
        card_w = qr_w + 60
        card_h = qr_h + 160

        card = Image.new('RGB', (card_w, card_h), color='#FFFFFF')
        draw = ImageDraw.Draw(card)

        font_brand = _get_font(20, bold=True)
        font_pos = _get_font(24, bold=True)
        font_code = _get_font(26, bold=True)
        font_subtitle = _get_font(14, bold=False)

        # Encabezado
        title_text = "SUBARASHII STORE"
        bbox = draw.textbbox((0, 0), title_text, font=font_brand)
        draw.text(((card_w - (bbox[2] - bbox[0])) // 2, 12), title_text, fill="#64748b", font=font_brand)

        pos_main, pos_sub = _get_slot_position_labels(slot, getattr(slot.showcase, 'total_columns', 8))
        bbox = draw.textbbox((0, 0), pos_main, font=font_pos)
        draw.text(((card_w - (bbox[2] - bbox[0])) // 2, 36), pos_main, fill="#0f172a", font=font_pos)

        # QR centrado
        qr_x = (card_w - qr_w) // 2
        card.paste(qr_img, (qr_x, 68))

        # Banner del código visible
        slot_text = slot.visible_code
        draw.rectangle([(15, qr_h + 74), (card_w - 15, qr_h + 115)], fill="#0f172a")
        bbox = draw.textbbox((0, 0), slot_text, font=font_code)
        draw.text(((card_w - (bbox[2] - bbox[0])) // 2, qr_h + 80), slot_text, fill="#fbbf24", font=font_code)

        # Subtítulo inferior
        sub_text = "Escanea para ver carta y precio"
        bbox = draw.textbbox((0, 0), sub_text, font=font_subtitle)
        draw.text(((card_w - (bbox[2] - bbox[0])) // 2, qr_h + 125), sub_text, fill="#475569", font=font_subtitle)

        # Borde exterior de recorte
        _draw_dashed_rect(draw, 4, 4, card_w - 4, card_h - 4, color="#cbd5e1", width=2)

        output = io.BytesIO()
        card.save(output, format='PNG')
        output.seek(0)
        return output

    @classmethod
    def generate_showcase_sheet_a4(
        cls,
        showcase: Showcase,
        slots: Optional[List[ShowcaseSlot]] = None,
        cols: int = 3,
        rows: int = 4,
        export_format: str = 'png',
        page_number: Optional[int] = None
    ) -> io.BytesIO:
        """
        Genera lámina(s) tamaño A4 estándar (2480 x 3508 px a 300 DPI) para imprimir y recortar.
        Cada tarjeta incluye:
          - Nombre de la vitrina y posición legible destacada (ej: POSICIÓN A-01 / Fila A • Columna 1)
          - Código QR de gran tamaño y alto contraste
          - Código visible en insignia oscura ([VIT-01-A01])
          - Guías punteadas de corte con tijera (✂️)

        Formatos soportados:
          - 'pdf' (multi-página vectorial 300 DPI listo para imprimir)
          - 'png' (imagen raster de alta fidelidad 300 DPI)
        """
        if slots is None:
            slots = list(showcase.slots.filter(is_active=True).order_by('slot_number'))

        # Dimensiones estándar A4 a 300 DPI
        sheet_w = 2480
        sheet_h = 3508
        margin_x = 90
        margin_top = 175
        margin_bottom = 90

        slots_per_page = max(1, cols * rows)
        total_slots = len(slots)
        total_pages = max(1, math.ceil(total_slots / slots_per_page))

        # Tipografías proporcionales a 300 DPI
        font_h1 = _get_font(46, bold=True)
        font_sub = _get_font(24, bold=False)
        font_page_num = _get_font(24, bold=True)
        font_footer = _get_font(22, bold=False)

        # Tipografías internas de cada tarjeta de posición
        font_card_brand = _get_font(22, bold=True)
        font_card_pos = _get_font(44, bold=True)
        font_card_subpos = _get_font(24, bold=True)
        font_card_code = _get_font(30, bold=True)
        font_card_inst = _get_font(20, bold=False)

        grid_w = sheet_w - (2 * margin_x)
        grid_h = sheet_h - margin_top - margin_bottom
        cell_w = grid_w // cols
        cell_h = grid_h // rows

        # Determinar qué páginas generar
        if export_format.lower() == 'png' and page_number is not None:
            pages_to_render = [max(1, min(page_number, total_pages))]
        elif export_format.lower() == 'png':
            pages_to_render = [1]
        else:
            pages_to_render = list(range(1, total_pages + 1))

        rendered_pages: List[Image.Image] = []

        for current_page in pages_to_render:
            page_img = Image.new('RGB', (sheet_w, sheet_h), color='#FFFFFF')
            draw = ImageDraw.Draw(page_img)

            # -------------------------------------------------------------
            # Encabezado A4 de la Vitrina
            # -------------------------------------------------------------
            header_title = f"SUBARASHII SMART SHOWCASE — {showcase.name.upper()} ({showcase.code})"
            draw.text((margin_x, 42), header_title, fill="#0f172a", font=font_h1)

            subtitle_text = f"Lámina de Códigos QR para Vitrina • Posiciones para recortar con tijera (✂️)"
            draw.text((margin_x, 102), subtitle_text, fill="#64748b", font=font_sub)

            page_indicator = f"Pág. {current_page} / {total_pages}"
            bbox_p = draw.textbbox((0, 0), page_indicator, font=font_page_num)
            draw.text((sheet_w - margin_x - (bbox_p[2] - bbox_p[0]), 102), page_indicator, fill="#0f172a", font=font_page_num)

            draw.line([(margin_x, 146), (sheet_w - margin_x, 146)], fill="#cbd5e1", width=3)

            # -------------------------------------------------------------
            # Cuadrícula de Tarjetas de Posición
            # -------------------------------------------------------------
            start_idx = (current_page - 1) * slots_per_page
            end_idx = min(start_idx + slots_per_page, total_slots)
            page_slots = slots[start_idx:end_idx]

            pad = 12

            for i, slot in enumerate(page_slots):
                r = i // cols
                c = i % cols

                x0 = margin_x + (c * cell_w)
                y0 = margin_top + (r * cell_h)
                x1 = x0 + cell_w
                y1 = y0 + cell_h

                cx0, cy0, cx1, cy1 = x0 + pad, y0 + pad, x1 - pad, y1 - pad

                # Guía de corte punteada perimetral
                _draw_dashed_rect(draw, cx0, cy0, cx1, cy1, color="#94a3b8", width=3)

                # Icono de tijera en la esquina superior izquierda
                draw.text((cx0 + 8, cy0 + 6), "✂", fill="#94a3b8", font=font_card_inst)

                # 1. Marca / Vitrina
                brand_tag = f"SUBARASHII • {showcase.code}"
                bbox = draw.textbbox((0, 0), brand_tag, font=font_card_brand)
                draw.text((cx0 + (cell_w - 2 * pad - (bbox[2] - bbox[0])) // 2, cy0 + 20), brand_tag, fill="#64748b", font=font_card_brand)

                # 2. Nombre de la Posición Destacada (ej: POSICIÓN A-01)
                pos_main, pos_sub = _get_slot_position_labels(slot, showcase.total_columns)
                bbox = draw.textbbox((0, 0), pos_main, font=font_card_pos)
                draw.text((cx0 + (cell_w - 2 * pad - (bbox[2] - bbox[0])) // 2, cy0 + 55), pos_main, fill="#0f172a", font=font_card_pos)

                # 3. Fila y Columna descriptiva
                bbox = draw.textbbox((0, 0), pos_sub, font=font_card_subpos)
                draw.text((cx0 + (cell_w - 2 * pad - (bbox[2] - bbox[0])) // 2, cy0 + 110), pos_sub, fill="#2563eb", font=font_card_subpos)

                # 4. Código QR de gran tamaño
                # Calculamos el tamaño disponible para el QR
                target_url = slot.get_public_url()
                box_sz = 10 if cols <= 3 else 8
                qr = qrcode.QRCode(
                    version=None,
                    error_correction=qrcode.constants.ERROR_CORRECT_M,
                    box_size=box_sz,
                    border=1
                )
                qr.add_data(target_url)
                qr.make(fit=True)
                qr_img = qr.make_image(fill_color="black", back_color="white").convert('RGB')

                qw, qh = qr_img.size
                qx = cx0 + (cell_w - 2 * pad - qw) // 2
                qy = cy0 + 155
                page_img.paste(qr_img, (qx, qy))

                # 5. Insignia / Pill del Código Visible
                badge_y = qy + qh + 20
                badge_w = min(360, cell_w - 2 * pad - 40)
                badge_h = 54
                bx0 = cx0 + (cell_w - 2 * pad - badge_w) // 2
                draw.rounded_rectangle([(bx0, badge_y), (bx0 + badge_w, badge_y + badge_h)], radius=12, fill="#0f172a")

                code_text = slot.visible_code
                bbox = draw.textbbox((0, 0), code_text, font=font_card_code)
                draw.text((bx0 + (badge_w - (bbox[2] - bbox[0])) // 2, badge_y + 10), code_text, fill="#fbbf24", font=font_card_code)

                # 6. Instrucción al cliente
                foot_text = "Escanea para ver carta y precio"
                bbox = draw.textbbox((0, 0), foot_text, font=font_card_inst)
                draw.text((cx0 + (cell_w - 2 * pad - (bbox[2] - bbox[0])) // 2, badge_y + badge_h + 12), foot_text, fill="#64748b", font=font_card_inst)

            # -------------------------------------------------------------
            # Pie de Página A4
            # -------------------------------------------------------------
            footer_line = "Instrucciones: Recorta cada tarjeta por las líneas punteadas (✂️) y colócala en el soporte o frente del espacio de la vitrina."
            bbox_f = draw.textbbox((0, 0), footer_line, font=font_footer)
            draw.text(((sheet_w - (bbox_f[2] - bbox_f[0])) // 2, sheet_h - 60), footer_line, fill="#94a3b8", font=font_footer)

            rendered_pages.append(page_img)

        # Exportación en memoria
        output = io.BytesIO()
        if export_format.lower() == 'pdf':
            # Guardar como PDF multi-página en alta resolución 300 DPI
            rendered_pages[0].save(
                output,
                format='PDF',
                save_all=True,
                append_images=rendered_pages[1:],
                resolution=300.0
            )
        else:
            # Guardar como PNG de 300 DPI
            rendered_pages[0].save(output, format='PNG', dpi=(300, 300))

        output.seek(0)
        return output
