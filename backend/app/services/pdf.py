from datetime import date
from decimal import Decimal
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import Business, Customer, Invoice, InvoiceItem, Payment
from app.services.invoicing import format_inr_plain

NAVY = colors.HexColor("#0A192F")
NAVY_LIGHT = colors.HexColor("#F4F7FC")
SLATE = colors.HexColor("#475569")
BORDER = colors.HexColor("#CBD5E1")
EMERALD = colors.HexColor("#059669")
RED = colors.HexColor("#DC2626")


def _base_styles():
    styles = getSampleStyleSheet()
    return {
        "title_white": ParagraphStyle(
            "TitleWhite",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=19,
            leading=23,
            textColor=colors.white,
        ),
        "sub_white": ParagraphStyle(
            "SubWhite",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#CBD5E1"),
        ),
        "label": ParagraphStyle(
            "Label",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=11,
            textColor=SLATE,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=NAVY,
        ),
        "body_bold": ParagraphStyle(
            "BodyBold",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=13,
            textColor=NAVY,
        ),
        "right": ParagraphStyle(
            "Right",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=NAVY,
            alignment=2,
        ),
        "right_bold": ParagraphStyle(
            "RightBold",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=13,
            textColor=NAVY,
            alignment=2,
        ),
        "foot": ParagraphStyle(
            "Foot",
            parent=styles["Normal"],
            fontSize=8,
            textColor=SLATE,
            alignment=1,
        ),
    }


def _business_address_html(business: Business) -> str:
    return (
        "<br/>".join(
            part
            for part in [
                business.legal_name or "",
                f"GSTIN: {business.gstin}" if business.gstin else "",
                f"{business.address}" if business.address else "",
                ", ".join(p for p in [business.city, business.pincode] if p),
                " | ".join(p for p in [business.email, business.phone] if p),
            ]
            if part
        )
        or "HisabFlow Workspace"
    )


def generate_invoice_pdf(
    *,
    invoice: Invoice,
    items: list[InvoiceItem],
    business: Business,
    customer: Customer,
    payments: list[Payment] | None = None,
) -> bytes:
    """Generate a professional INR GST Tax Invoice PDF including saved payment history."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=f"Invoice {invoice.invoice_number}",
        author=business.name,
    )

    s = _base_styles()
    elements: list[object] = []

    status_label = invoice.status.value.replace("_", " ").upper()
    header_data = [
        [
            Paragraph(f"{business.name}", s["title_white"]),
            Paragraph(
                f"TAX INVOICE<br/><font size='9' color='#34D399'>{status_label}</font>",
                ParagraphStyle("InvTag", parent=s["title_white"], fontSize=14, leading=18, alignment=2),
            ),
        ],
        [
            Paragraph(_business_address_html(business), s["sub_white"]),
            Paragraph(
                f"<b>Invoice #:</b> {invoice.invoice_number}<br/>"
                f"<b>Issue Date:</b> {invoice.issue_date.isoformat()}<br/>"
                f"<b>Due Date:</b> {invoice.due_date.isoformat() if invoice.due_date else '—'}<br/>"
                f"<b>Place of Supply:</b> {invoice.place_of_supply or '—'}",
                ParagraphStyle("MetaWhite", parent=s["sub_white"], alignment=2),
            ),
        ],
    ]
    header_table = Table(header_data, colWidths=[105 * mm, 73 * mm])
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, 0), 12),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 12),
            ]
        )
    )
    elements.append(header_table)
    elements.append(Spacer(1, 7 * mm))

    customer_lines = [
        f"<b>{customer.name}</b>",
        customer.company_name or "",
        f"GSTIN: {customer.gstin}" if customer.gstin else "",
        customer.billing_address or "",
        " | ".join(p for p in [customer.email, customer.phone] if p),
    ]
    balance_due = max(Decimal("0.00"), invoice.total_amount - invoice.amount_paid)

    bill_data = [
        [Paragraph("BILL TO", s["label"]), Paragraph("AMOUNT SUMMARY", s["label"])],
        [
            Paragraph("<br/>".join(line for line in customer_lines if line), s["body"]),
            Paragraph(
                f"<b>Total Invoice:</b> INR {format_inr_plain(invoice.total_amount)}<br/>"
                f"<b>Amount Paid:</b> <font color='#059669'>INR {format_inr_plain(invoice.amount_paid)}</font><br/>"
                f"<b>Balance Due:</b> <font color='#DC2626'>INR {format_inr_plain(balance_due)}</font>",
                s["body"],
            ),
        ],
    ]
    bill_table = Table(bill_data, colWidths=[105 * mm, 73 * mm])
    bill_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (1, 0), (1, -1), NAVY_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(bill_table)
    elements.append(Spacer(1, 7 * mm))

    table_rows: list[list[object]] = [
        [
            Paragraph("ITEM / DESCRIPTION", s["label"]),
            Paragraph("HSN/SAC", s["label"]),
            Paragraph("QTY", ParagraphStyle("LHRight", parent=s["label"], alignment=2)),
            Paragraph("RATE (INR)", ParagraphStyle("LRRight", parent=s["label"], alignment=2)),
            Paragraph("DISC", ParagraphStyle("LDRight", parent=s["label"], alignment=2)),
            Paragraph("GST %", ParagraphStyle("LGRight", parent=s["label"], alignment=2)),
            Paragraph("TOTAL (INR)", ParagraphStyle("LTRight", parent=s["label"], alignment=2)),
        ]
    ]
    for item in items:
        table_rows.append(
            [
                Paragraph(item.description, s["body"]),
                Paragraph(item.hsn_sac_code or "—", s["body"]),
                Paragraph(f"{item.quantity.normalize():f}", s["right"]),
                Paragraph(format_inr_plain(item.unit_price), s["right"]),
                Paragraph(format_inr_plain(item.discount_amount), s["right"]),
                Paragraph(f"{item.tax_rate:.2f}%", s["right"]),
                Paragraph(format_inr_plain(item.line_total), s["right_bold"]),
            ]
        )

    items_table = Table(
        table_rows,
        colWidths=[58 * mm, 20 * mm, 16 * mm, 24 * mm, 18 * mm, 16 * mm, 26 * mm],
        repeatRows=1,
    )
    items_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY_LIGHT),
                ("LINEBELOW", (0, 0), (-1, 0), 1, NAVY),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(items_table)
    elements.append(Spacer(1, 6 * mm))

    totals_rows: list[list[object]] = [
        [Paragraph("Subtotal (Gross)", s["body"]), Paragraph(f"INR {format_inr_plain(invoice.subtotal)}", s["right"])],
    ]
    if invoice.discount_amount > Decimal("0.00"):
        totals_rows.append(
            [Paragraph("Total Discount", s["body"]), Paragraph(f"- INR {format_inr_plain(invoice.discount_amount)}", s["right"])]
        )
    if invoice.cgst_amount > Decimal("0.00"):
        totals_rows.append([Paragraph("CGST", s["body"]), Paragraph(f"INR {format_inr_plain(invoice.cgst_amount)}", s["right"])])
    if invoice.sgst_amount > Decimal("0.00"):
        totals_rows.append([Paragraph("SGST", s["body"]), Paragraph(f"INR {format_inr_plain(invoice.sgst_amount)}", s["right"])])
    if invoice.igst_amount > Decimal("0.00"):
        totals_rows.append([Paragraph("IGST", s["body"]), Paragraph(f"INR {format_inr_plain(invoice.igst_amount)}", s["right"])])
    if (
        invoice.cgst_amount == Decimal("0.00")
        and invoice.sgst_amount == Decimal("0.00")
        and invoice.igst_amount == Decimal("0.00")
    ):
        totals_rows.append([Paragraph("GST", s["body"]), Paragraph(f"INR {format_inr_plain(invoice.tax_amount)}", s["right"])])

    totals_rows.append(
        [
            Paragraph("GRAND TOTAL", ParagraphStyle("GTL", parent=s["body_bold"], textColor=colors.white)),
            Paragraph(
                f"INR {format_inr_plain(invoice.total_amount)}",
                ParagraphStyle("GTR", parent=s["right_bold"], textColor=colors.white),
            ),
        ]
    )
    totals_table = Table(totals_rows, colWidths=[45 * mm, 36 * mm], hAlign="RIGHT")
    totals_table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -2), 0.4, BORDER),
                ("BACKGROUND", (0, -1), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(totals_table)

    # Saved payment transactions section
    active_payments = [p for p in (payments or []) if not p.is_voided]
    if active_payments:
        elements.append(Spacer(1, 7 * mm))
        elements.append(Paragraph("RECORDED PAYMENTS", s["label"]))
        elements.append(Spacer(1, 2 * mm))
        pay_rows: list[list[object]] = [
            [
                Paragraph("RECEIPT #", s["label"]),
                Paragraph("DATE", s["label"]),
                Paragraph("METHOD", s["label"]),
                Paragraph("REFERENCE", s["label"]),
                Paragraph("AMOUNT (INR)", ParagraphStyle("PRRight", parent=s["label"], alignment=2)),
            ]
        ]
        for pay in active_payments:
            pay_rows.append(
                [
                    Paragraph(pay.receipt_number or "—", s["body"]),
                    Paragraph(pay.payment_date.isoformat(), s["body"]),
                    Paragraph(pay.method.value.replace("_", " ").upper(), s["body"]),
                    Paragraph(pay.reference_number or "—", s["body"]),
                    Paragraph(format_inr_plain(pay.amount), s["right_bold"]),
                ]
            )
        pay_table = Table(pay_rows, colWidths=[34 * mm, 26 * mm, 34 * mm, 48 * mm, 36 * mm])
        pay_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), NAVY_LIGHT),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.8, EMERALD),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elements.append(pay_table)

    elements.append(Spacer(1, 7 * mm))
    if invoice.notes or invoice.terms:
        footer_rows = []
        if invoice.notes:
            footer_rows.append([Paragraph("NOTES", s["label"]), Paragraph(invoice.notes, s["body"])])
        if invoice.terms:
            footer_rows.append([Paragraph("PAYMENT TERMS", s["label"]), Paragraph(invoice.terms, s["body"])])
        footer_table = Table(footer_rows, colWidths=[34 * mm, 144 * mm])
        footer_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), NAVY_LIGHT),
                    ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(footer_table)
        elements.append(Spacer(1, 6 * mm))

    elements.append(Paragraph("Generated by HisabFlow — Computer-generated GST tax invoice.", s["foot"]))
    doc.build(elements)
    return buffer.getvalue()


def generate_payment_receipt_pdf(
    *,
    payment: Payment,
    invoice: Invoice | None,
    business: Business,
    customer: Customer | None,
) -> bytes:
    """Generate a professional A4 Payment Receipt PDF backed by actual saved payment data."""
    buffer = BytesIO()
    receipt_num = payment.receipt_number or payment.id[:8].upper()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=f"Payment Receipt {receipt_num}",
        author=business.name,
    )
    s = _base_styles()
    elements: list[object] = []

    status_tag = "VOIDED / REVERSED" if payment.is_voided else "PAYMENT RECEIVED"
    tag_color = "#FCA5A5" if payment.is_voided else "#34D399"
    header = Table(
        [
            [
                Paragraph(business.name, s["title_white"]),
                Paragraph(
                    f"PAYMENT RECEIPT<br/><font size='9' color='{tag_color}'>{status_tag}</font>",
                    ParagraphStyle("RTag", parent=s["title_white"], fontSize=14, leading=18, alignment=2),
                ),
            ],
            [
                Paragraph(_business_address_html(business), s["sub_white"]),
                Paragraph(
                    f"<b>Receipt #:</b> {receipt_num}<br/>"
                    f"<b>Payment Date:</b> {payment.payment_date.isoformat()}<br/>"
                    f"<b>Method:</b> {payment.method.value.replace('_', ' ').upper()}",
                    ParagraphStyle("RMeta", parent=s["sub_white"], alignment=2),
                ),
            ],
        ],
        colWidths=[105 * mm, 73 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, 0), 12),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 12),
            ]
        )
    )
    elements.append(header)
    elements.append(Spacer(1, 8 * mm))

    amount_box = Table(
        [
            [
                Paragraph("AMOUNT RECEIVED", s["label"]),
                Paragraph(
                    f"<font size='18' color='#059669'><b>INR {format_inr_plain(payment.amount)}</b></font>",
                    s["right"],
                ),
            ]
        ],
        colWidths=[80 * mm, 98 * mm],
    )
    amount_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY_LIGHT),
                ("BOX", (0, 0), (-1, -1), 1, EMERALD if not payment.is_voided else RED),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    elements.append(amount_box)
    elements.append(Spacer(1, 8 * mm))

    detail_rows = [
        [Paragraph("Received From", s["label"]), Paragraph(customer.name if customer else "—", s["body_bold"])],
        [Paragraph("Customer GSTIN", s["label"]), Paragraph((customer.gstin if customer else None) or "—", s["body"])],
        [Paragraph("Applied Invoice", s["label"]), Paragraph(invoice.invoice_number if invoice else "—", s["body_bold"])],
        [Paragraph("Reference / UTR #", s["label"]), Paragraph(payment.reference_number or "—", s["body"])],
        [Paragraph("Payment Method", s["label"]), Paragraph(payment.method.value.replace("_", " ").upper(), s["body"])],
        [Paragraph("Payment Date", s["label"]), Paragraph(payment.payment_date.isoformat(), s["body"])],
    ]
    if invoice:
        remaining = max(Decimal("0.00"), invoice.total_amount - invoice.amount_paid)
        detail_rows.append([Paragraph("Invoice Total", s["label"]), Paragraph(f"INR {format_inr_plain(invoice.total_amount)}", s["body"])])
        detail_rows.append([Paragraph("Total Paid on Invoice", s["label"]), Paragraph(f"INR {format_inr_plain(invoice.amount_paid)}", s["body"])])
        detail_rows.append([Paragraph("Remaining Balance Due", s["label"]), Paragraph(f"INR {format_inr_plain(remaining)}", s["body_bold"])])
    if payment.notes:
        detail_rows.append([Paragraph("Notes", s["label"]), Paragraph(payment.notes, s["body"])])
    if payment.is_voided:
        detail_rows.append([Paragraph("Void Reason", s["label"]), Paragraph(payment.void_reason or "Reversed", s["body"])])

    detail_table = Table(detail_rows, colWidths=[56 * mm, 122 * mm])
    detail_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("BACKGROUND", (0, 0), (0, -1), NAVY_LIGHT),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(detail_table)
    elements.append(Spacer(1, 10 * mm))
    elements.append(Paragraph("Generated by HisabFlow — Computer-generated payment receipt.", s["foot"]))

    doc.build(elements)
    return buffer.getvalue()


def generate_customer_statement_pdf(
    *,
    business: Business,
    customer: Customer,
    statement_rows: list[dict[str, object]],
    total_invoiced: Decimal,
    total_paid: Decimal,
    outstanding_balance: Decimal,
    from_date: date | None = None,
    to_date: date | None = None,
) -> bytes:
    """Generate a professional A4 Customer Payment Statement PDF."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=f"Statement - {customer.name}",
        author=business.name,
    )
    s = _base_styles()
    elements: list[object] = []

    period_label = (
        f"{from_date.isoformat() if from_date else 'Beginning'} to {to_date.isoformat() if to_date else date.today().isoformat()}"
    )
    header = Table(
        [
            [
                Paragraph(business.name, s["title_white"]),
                Paragraph(
                    "CUSTOMER STATEMENT",
                    ParagraphStyle("STag", parent=s["title_white"], fontSize=14, leading=18, alignment=2),
                ),
            ],
            [
                Paragraph(_business_address_html(business), s["sub_white"]),
                Paragraph(
                    f"<b>Customer:</b> {customer.name}<br/>"
                    f"<b>Period:</b> {period_label}<br/>"
                    f"<b>Generated:</b> {date.today().isoformat()}",
                    ParagraphStyle("SMeta", parent=s["sub_white"], alignment=2),
                ),
            ],
        ],
        colWidths=[100 * mm, 78 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, 0), 12),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 12),
            ]
        )
    )
    elements.append(header)
    elements.append(Spacer(1, 6 * mm))

    summary_table = Table(
        [
            [
                Paragraph("TOTAL INVOICED", s["label"]),
                Paragraph("TOTAL PAID", s["label"]),
                Paragraph("OUTSTANDING BALANCE", s["label"]),
            ],
            [
                Paragraph(f"<b>INR {format_inr_plain(total_invoiced)}</b>", s["body"]),
                Paragraph(f"<font color='#059669'><b>INR {format_inr_plain(total_paid)}</b></font>", s["body"]),
                Paragraph(
                    f"<font color='#{'DC2626' if outstanding_balance > 0 else '059669'}'><b>INR {format_inr_plain(outstanding_balance)}</b></font>",
                    s["body"],
                ),
            ],
        ],
        colWidths=[59 * mm, 59 * mm, 60 * mm],
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 6 * mm))

    rows: list[list[object]] = [
        [
            Paragraph("DATE", s["label"]),
            Paragraph("TYPE", s["label"]),
            Paragraph("DESCRIPTION / REF", s["label"]),
            Paragraph("DEBIT (INR)", ParagraphStyle("DR", parent=s["label"], alignment=2)),
            Paragraph("CREDIT (INR)", ParagraphStyle("CR", parent=s["label"], alignment=2)),
            Paragraph("BALANCE (INR)", ParagraphStyle("BR", parent=s["label"], alignment=2)),
        ]
    ]
    for row in statement_rows:
        debit = row["debit"]
        credit = row["credit"]
        balance = row["running_balance"]
        rows.append(
            [
                Paragraph(str(row["entry_date"]), s["body"]),
                Paragraph(str(row["entry_type"]).upper(), s["body"]),
                Paragraph(str(row["description"]), s["body"]),
                Paragraph(format_inr_plain(debit) if debit > Decimal("0.00") else "—", s["right"]),  # type: ignore[operator]
                Paragraph(format_inr_plain(credit) if credit > Decimal("0.00") else "—", s["right"]),  # type: ignore[operator]
                Paragraph(format_inr_plain(balance), s["right_bold"]),  # type: ignore[arg-type]
            ]
        )

    if len(rows) == 1:
        rows.append([Paragraph("No finalized invoices or payments in this period.", s["body"]), "", "", "", "", ""])

    ledger = Table(rows, colWidths=[24 * mm, 20 * mm, 58 * mm, 25 * mm, 25 * mm, 26 * mm], repeatRows=1)
    ledger.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY_LIGHT),
                ("LINEBELOW", (0, 0), (-1, 0), 1, NAVY),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(ledger)
    elements.append(Spacer(1, 8 * mm))
    elements.append(Paragraph("Generated by HisabFlow — Computer-generated customer payment statement.", s["foot"]))

    doc.build(elements)
    return buffer.getvalue()
