"""Local PDF output with ReportLab: no external service, no system libraries (FR-095, FR-109)."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.modules.clients.models import Client
from app.modules.finance.models import Invoice, InvoiceItem
from app.modules.settings.schemas import BusinessProfile

INK = colors.HexColor("#1f2937")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#d1d5db")
STYLES = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=STYLES["BodyText"], fontSize=9, leading=12, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, textColor=MUTED)
TITLE = ParagraphStyle("title", parent=STYLES["Title"], fontSize=20, alignment=0, textColor=INK)
RIGHT = ParagraphStyle("right", parent=BODY, alignment=TA_RIGHT)


def _p(text: str | None, style: ParagraphStyle = BODY) -> Paragraph:
    """User text is escaped because Paragraph reads a small XML dialect."""
    return Paragraph(escape(text or "").replace("\n", "<br/>"), style)


def _money(amount: object, currency: str) -> str:
    return f"{amount:,.2f} {currency}"


def _build(story: list[object], title: str, pagesize: tuple[float, float] = A4) -> bytes:
    buffer = BytesIO()
    SimpleDocTemplate(
        buffer, pagesize=pagesize, title=title, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
    ).build(story)  # fmt: skip
    return buffer.getvalue()


def _grid(data: list[list[object]], widths: list[float], numeric_from: int) -> Table:
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TEXTCOLOR", (0, 0), (-1, -1), INK),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
                ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINE),
                ("ALIGN", (numeric_from, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def invoice_pdf(
    invoice: Invoice, items: list[InvoiceItem], client: Client, profile: BusinessProfile
) -> bytes:
    cur = invoice.currency
    seller = [
        _p(profile.name or "Your business", ParagraphStyle("s", parent=BODY, fontName="Helvetica-Bold"))
    ]
    seller += [_p(profile.address), _p(f"Tax ID: {profile.tax_id}" if profile.tax_id else None)]
    buyer = [_p("Bill to", SMALL), _p(client.company or client.name)]
    if client.company:
        buyer.append(_p(client.name))
    buyer.append(_p(client.country))
    meta = [
        _p(f"Issue date: {invoice.issue_date or '-'}", RIGHT),
        _p(f"Due date: {invoice.due_date or '-'}", RIGHT),
        _p(f"Currency: {cur}", RIGHT),
    ]
    rows: list[list[object]] = [["Description", "Qty", "Unit price", "Amount"]]
    rows += [
        [_p(i.description), f"{i.quantity:g}", f"{i.unit_price:,.2f}", f"{i.amount:,.2f}"] for i in items
    ]
    sums = [("Subtotal", invoice.subtotal)]
    if invoice.discount_amount:
        sums.append(("Discount", -invoice.discount_amount))
    if invoice.tax_percent:
        sums.append((f"Tax ({invoice.tax_percent:g}%)", invoice.tax_amount))
    summary = Table(
        [[label, f"{value:,.2f}"] for label, value in sums] + [["Total due", _money(invoice.total, cur)]],
        colWidths=[40 * mm, 40 * mm], hAlign="RIGHT",
    )  # fmt: skip
    summary.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.8, INK),
            ]
        )
    )
    story: list[object] = [
        Paragraph(f"Invoice {escape(invoice.number or 'DRAFT')}", TITLE),
        Table([[seller, meta]], colWidths=[95 * mm, 70 * mm], style=[("VALIGN", (0, 0), (-1, -1), "TOP")]),
        Spacer(1, 8 * mm),
        Table([[buyer]], colWidths=[165 * mm], style=[("VALIGN", (0, 0), (-1, -1), "TOP")]),
        Spacer(1, 8 * mm),
        _grid(rows, [95 * mm, 20 * mm, 25 * mm, 25 * mm], numeric_from=1),
        Spacer(1, 5 * mm),
        summary,
    ]
    if invoice.notes:
        story += [Spacer(1, 8 * mm), _p("Notes", SMALL), _p(invoice.notes)]
    if profile.payment_instructions:
        story += [Spacer(1, 6 * mm), _p("Payment instructions", SMALL), _p(profile.payment_instructions)]
    return _build(story, f"Invoice {invoice.number or 'DRAFT'}")


def table_pdf(
    title: str, subtitle: str, columns: list[str], rows: list[list[str]], numeric_from: int
) -> bytes:
    """A landscape table report; the columns from numeric_from on are right-aligned."""
    page = (A4[1], A4[0])
    width = page[0] - 36 * mm
    data: list[list[object]] = [columns] + [
        [_p(cell) if i < numeric_from else cell for i, cell in enumerate(r)] for r in rows
    ]
    story: list[object] = [Paragraph(escape(title), TITLE), _p(subtitle, SMALL), Spacer(1, 5 * mm)]
    story.append(_grid(data, [width / len(columns)] * len(columns), numeric_from=numeric_from))
    return _build(story, title, page)
