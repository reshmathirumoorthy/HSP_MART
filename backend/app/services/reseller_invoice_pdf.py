"""Server-side PDF generator for reseller-issued end-customer invoices.

Uses stored database fields verbatim (never recalculates or invents seller/tax details).
Whenever `isDemo` is true, renders a prominent diagonal watermark ("DEMO - NOT A TAX INVOICE")
and a header warning banner on EVERY PDF page.
"""
from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .reseller_invoices import DEMO_WATERMARK

ESPRESSO = colors.HexColor("#160D08")
CHOCOLATE = colors.HexColor("#2B1C15")
GOLD = colors.HexColor("#B99352")
IVORY_TINT = colors.HexColor("#F7F2E9")
BORDER_WARM = colors.HexColor("#D8CBB6")
TEXT_DARK = colors.HexColor("#1E1712")
TEXT_MUTED = colors.HexColor("#5B4E42")
WARN_BG = colors.HexColor("#FBF1E3")
WARN_TEXT = colors.HexColor("#8A3A14")

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_-]+")


def safe_pdf_filename(invoice_number: str | None) -> str:
    """Return a strict ASCII allowlisted filename immune to traversal or header injection."""
    cleaned = _SAFE_FILENAME_RE.sub("", str(invoice_number or "")).strip("_-")[:64]
    if not cleaned:
        cleaned = "invoice"
    return f"reseller-invoice-{cleaned}.pdf"


def _fmt_inr(paise: int | None) -> str:
    val = int(paise or 0)
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    rupees, rem = divmod(abs_val, 100)
    s = str(rupees)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        parts.reverse()
        s = ",".join(parts) + "," + last3
    return f"{sign}Rs. {s}.{rem:02d}"


def _fmt_rate(bps: int | None) -> str:
    val = int(bps or 0)
    pct = val / 100.0
    if pct.is_integer():
        return f"{int(pct)}%"
    return f"{pct:.2f}%"


def _esc(val: object) -> str:
    return escape(str(val if val is not None else ""))


def _tax_mode_label(tax_mode: str | None) -> str:
    if tax_mode == "intra_cgst_sgst":
        return "Intra-state (CGST + SGST)"
    if tax_mode == "inter_igst":
        return "Inter-state (IGST)"
    return str(tax_mode or "-")


def render_reseller_invoice_pdf(invoice: dict, items: list[dict]) -> bytes:
    """Render an invoice + line items dict (as returned by get_reseller_invoice) to PDF bytes."""
    buf = io.BytesIO()
    is_demo = bool(invoice.get("isDemo"))
    watermark_text = str(invoice.get("demoWatermark") or DEMO_WATERMARK).strip()
    if is_demo and DEMO_WATERMARK not in watermark_text:
        watermark_text = DEMO_WATERMARK

    top_margin = 28 * mm if is_demo else 18 * mm
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=top_margin,
        bottomMargin=18 * mm,
        title=f"Reseller Invoice {invoice.get('number') or ''}",
        author="HSP Mart",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "InvTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=19,
        textColor=ESPRESSO,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "InvSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=TEXT_MUTED,
    )
    section_label = ParagraphStyle(
        "SectionLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.5,
        leading=10,
        textColor=GOLD,
        spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "InvBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=TEXT_DARK,
    )
    cell_style = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=TEXT_DARK,
    )
    cell_bold = ParagraphStyle(
        "CellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
    )
    cell_right = ParagraphStyle(
        "CellRight",
        parent=cell_style,
        alignment=2,  # RIGHT
    )
    cell_right_bold = ParagraphStyle(
        "CellRightBold",
        parent=cell_right,
        fontName="Helvetica-Bold",
    )

    def _draw_header_and_footer(canvas, doc_obj):
        width, height = A4
        canvas.saveState()

        # Header warning bar on EVERY page for demo invoices
        if is_demo:
            bar_h = 11 * mm
            bar_y = height - bar_h - 6 * mm
            canvas.setFillColor(WARN_BG)
            canvas.setStrokeColor(GOLD)
            canvas.setLineWidth(0.8)
            canvas.rect(14 * mm, bar_y, width - 28 * mm, bar_h, fill=1, stroke=1)
            canvas.setFillColor(WARN_TEXT)
            canvas.setFont("Helvetica-Bold", 9)
            canvas.drawCentredString(width / 2.0, bar_y + 6.3 * mm, watermark_text)
            canvas.setFont("Helvetica", 7)
            canvas.drawCentredString(
                width / 2.0,
                bar_y + 2.2 * mm,
                "Synthetic demo fixture data only. Not a valid GST tax invoice. No IRN / e-invoice / e-way bill.",
            )

        # Page footer on every page
        canvas.setStrokeColor(BORDER_WARM)
        canvas.setLineWidth(0.6)
        canvas.line(14 * mm, 13 * mm, width - 14 * mm, 13 * mm)
        canvas.setFillColor(TEXT_MUTED)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(14 * mm, 9 * mm, f"Invoice: {invoice.get('number') or '-'}")
        canvas.drawRightString(width - 14 * mm, 9 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    class _DemoWatermarkCanvas(pdfcanvas.Canvas):
        def showPage(self):
            if is_demo:
                width, height = A4
                self.saveState()
                self.translate(width / 2.0, height / 2.0)
                self.rotate(40)
                self.setFillColor(WARN_TEXT)
                try:
                    self.setFillAlpha(0.16)
                except Exception:
                    pass
                self.setFont("Helvetica-Bold", 34)
                self.drawCentredString(0, 6, watermark_text)
                self.setFont("Helvetica-Bold", 12)
                self.drawCentredString(0, -16, "SYNTHETIC DEMO RECORD - DO NOT USE FOR TAX FILING")
                self.restoreState()
            super().showPage()

    story: list = []

    heading = "DEMO RESELLER INVOICE" if is_demo else "RESELLER INVOICE"
    story.append(Paragraph(heading, title_style))
    story.append(
        Paragraph(
            f"Invoice No: <b>{_esc(invoice.get('number'))}</b> &nbsp;|&nbsp; "
            f"Issue Date: <b>{_esc(invoice.get('issueDate'))}</b> &nbsp;|&nbsp; "
            f"Status: <b>{_esc(str(invoice.get('status') or '').upper())}</b> &nbsp;|&nbsp; "
            f"Currency: <b>{_esc(invoice.get('currency') or 'INR')}</b>",
            subtitle_style,
        )
    )
    story.append(Spacer(1, 5 * mm))

    # Seller & Buyer metadata table
    seller_lines = [
        Paragraph("SELLER" + (" (DEMO FIXTURE)" if is_demo else ""), section_label),
        Paragraph(f"<b>{_esc(invoice.get('sellerName') or '-')}</b>", body_style),
        Paragraph(_esc(invoice.get("sellerAddress") or "-"), body_style),
        Paragraph(f"GSTIN: {_esc(invoice.get('sellerGstin') or '-')}", body_style),
        Paragraph(f"State Code: {_esc(invoice.get('sellerStateCode') or '-')}", body_style),
    ]

    buyer_lines = [
        Paragraph("BUYER / RECIPIENT", section_label),
        Paragraph(f"<b>{_esc(invoice.get('buyerName') or '-')}</b>", body_style),
        Paragraph(_esc(invoice.get("buyerAddress") or "-"), body_style),
    ]
    if invoice.get("buyerGstin"):
        buyer_lines.append(Paragraph(f"Buyer GSTIN: {_esc(invoice.get('buyerGstin'))}", body_style))
    if invoice.get("buyerEmail"):
        buyer_lines.append(Paragraph(f"Email: {_esc(invoice.get('buyerEmail'))}", body_style))
    if invoice.get("buyerPhone"):
        buyer_lines.append(Paragraph(f"Phone: {_esc(invoice.get('buyerPhone'))}", body_style))
    buyer_lines.append(Paragraph(f"Buyer State Code: {_esc(invoice.get('buyerStateCode') or '-')}", body_style))

    party_table = Table([[seller_lines, buyer_lines]], colWidths=[90 * mm, 92 * mm])
    party_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), IVORY_TINT),
                ("BOX", (0, 0), (-1, -1), 0.75, BORDER_WARM),
                ("LINEBEFORE", (1, 0), (1, 0), 0.5, BORDER_WARM),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(party_table)
    story.append(Spacer(1, 3.5 * mm))

    pos_name = invoice.get("placeOfSupplyName") or "-"
    pos_code = invoice.get("placeOfSupplyStateCode") or "-"
    reverse_charge = bool(invoice.get("reverseCharge"))
    meta_table = Table(
        [
            [
                Paragraph(f"<b>Place of Supply:</b> {_esc(pos_name)} ({_esc(pos_code)})", cell_style),
                Paragraph(f"<b>Tax Mode:</b> {_esc(_tax_mode_label(invoice.get('taxMode')))}", cell_style),
                Paragraph(f"<b>Reverse Charge:</b> {'Yes' if reverse_charge else 'No'}", cell_style),
            ]
        ],
        colWidths=[70 * mm, 66 * mm, 46 * mm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER_WARM),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER_WARM),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 4.5 * mm))

    # Line items table (repeats header row across page breaks)
    header_style = ParagraphStyle(
        "Th",
        parent=cell_bold,
        fontSize=7,
        textColor=colors.white,
    )
    header_right = ParagraphStyle("ThR", parent=header_style, alignment=2)
    rows = [
        [
            Paragraph("#", header_style),
            Paragraph("Description", header_style),
            Paragraph("HSN/SAC", header_style),
            Paragraph("Qty", header_right),
            Paragraph("Unit", header_style),
            Paragraph("Rate", header_right),
            Paragraph("Disc.", header_right),
            Paragraph("Taxable", header_right),
            Paragraph("GST", header_right),
            Paragraph("CGST", header_right),
            Paragraph("SGST", header_right),
            Paragraph("IGST", header_right),
            Paragraph("Total", header_right),
        ]
    ]

    for idx, it in enumerate(items, start=1):
        taxable_paise = it.get("taxableValuePaise")
        if taxable_paise is None:
            taxable_paise = it.get("lineSubtotalPaise", 0)
        rows.append(
            [
                Paragraph(str(idx), cell_style),
                Paragraph(_esc(it.get("description") or "-"), cell_style),
                Paragraph(_esc(it.get("hsnSac") or "-"), cell_style),
                Paragraph(str(it.get("quantity", 0)), cell_right),
                Paragraph(_esc(it.get("uom") or "-"), cell_style),
                Paragraph(_fmt_inr(it.get("unitPricePaise")), cell_right),
                Paragraph(_fmt_inr(it.get("discountPaise")), cell_right),
                Paragraph(_fmt_inr(taxable_paise), cell_right),
                Paragraph(_fmt_rate(it.get("taxRateBps")), cell_right),
                Paragraph(_fmt_inr(it.get("cgstPaise")), cell_right),
                Paragraph(_fmt_inr(it.get("sgstPaise")), cell_right),
                Paragraph(_fmt_inr(it.get("igstPaise")), cell_right),
                Paragraph(_fmt_inr(it.get("lineTotalPaise")), cell_right_bold),
            ]
        )

    col_widths = [
        5.5 * mm,   # #
        23.5 * mm,  # Description
        24.5 * mm,  # HSN/SAC
        7 * mm,     # Qty
        8 * mm,     # Unit
        15.5 * mm,  # Rate
        13.5 * mm,  # Disc
        15.5 * mm,  # Taxable
        8 * mm,     # GST
        14.5 * mm,  # CGST
        14.5 * mm,  # SGST
        15 * mm,    # IGST
        17 * mm,    # Total
    ]
    items_table = Table(rows, colWidths=col_widths, repeatRows=1)
    items_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ESPRESSO),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, IVORY_TINT]),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER_WARM),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER_WARM),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(items_table)
    story.append(Spacer(1, 5 * mm))

    # Totals summary using stored DB values (and safe nullish fallback for taxableValuePaise)
    subtotal_paise = int(invoice.get("subtotalPaise") or 0)
    discount_paise = invoice.get("discountPaise")
    if discount_paise is None:
        discount_paise = sum(int(it.get("discountPaise") or 0) for it in items)
    taxable_paise = invoice.get("taxableValuePaise")
    if taxable_paise is None:
        taxable_paise = subtotal_paise
    cgst_paise = int(invoice.get("cgstPaise") or 0)
    sgst_paise = int(invoice.get("sgstPaise") or 0)
    igst_paise = int(invoice.get("igstPaise") or 0)
    tax_paise = int(invoice.get("taxPaise") or 0)
    total_paise = int(invoice.get("totalPaise") or 0)

    summary_rows = [
        [Paragraph("Line Subtotal", cell_style), Paragraph(_fmt_inr(subtotal_paise), cell_right)],
        [Paragraph("Total Discount", cell_style), Paragraph(f"- {_fmt_inr(discount_paise)}", cell_right)],
        [Paragraph("Total Taxable Value", cell_bold), Paragraph(_fmt_inr(taxable_paise), cell_right_bold)],
        [Paragraph("CGST", cell_style), Paragraph(_fmt_inr(cgst_paise), cell_right)],
        [Paragraph("SGST", cell_style), Paragraph(_fmt_inr(sgst_paise), cell_right)],
        [Paragraph("IGST", cell_style), Paragraph(_fmt_inr(igst_paise), cell_right)],
        [Paragraph("Total Tax", cell_style), Paragraph(_fmt_inr(tax_paise), cell_right)],
        [Paragraph("Grand Total", cell_bold), Paragraph(_fmt_inr(total_paise), cell_right_bold)],
    ]
    summary_table = Table(summary_rows, colWidths=[46 * mm, 32 * mm], hAlign="RIGHT")
    summary_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.75, BORDER_WARM),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER_WARM),
                ("BACKGROUND", (0, -1), (-1, -1), IVORY_TINT),
                ("LINEABOVE", (0, -1), (-1, -1), 1.0, GOLD),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_table)

    if reverse_charge:
        story.append(Spacer(1, 3 * mm))
        story.append(
            Paragraph(
                "<b>Reverse Charge Indicator:</b> Marked as Reverse Charge (demo flag stored on record).",
                subtitle_style,
            )
        )

    if invoice.get("notes"):
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph(f"<b>Notes:</b> {_esc(invoice.get('notes'))}", body_style))

    doc.build(
        story,
        onFirstPage=_draw_header_and_footer,
        onLaterPages=_draw_header_and_footer,
        canvasmaker=_DemoWatermarkCanvas,
    )
    return buf.getvalue()
