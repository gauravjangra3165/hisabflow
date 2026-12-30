from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GSTRecord, Invoice
from app.services.invoicing import LineItemInput, calculate_invoice_totals


def _register_and_headers(
    client: TestClient,
    *,
    email: str,
    full_name: str,
    business_name: str,
    state_code: str | None = None,
) -> tuple[str, dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "business_name": business_name,
            "email": email,
            "password": "StrongPassword1",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    biz_id = data["active_business"]["id"]
    headers = {"Authorization": f"Bearer {data['access_token']}"}

    if state_code:
        upd = client.patch(
            f"/api/v1/businesses/{biz_id}",
            headers=headers,
            json={"state_code": state_code},
        )
        assert upd.status_code == 200, upd.text

    return biz_id, headers


def _create_customer(
    client: TestClient,
    biz_id: str,
    headers: dict[str, str],
    **overrides,
) -> dict:
    payload = {
        "name": "Acme Corp India",
        "company_name": "Acme Technologies Pvt Ltd",
        "email": "billing@acmecorp.in",
        "phone": "+919876543210",
        "gstin": "27AAPFU0939F1ZV",
        "state_code": "27",
        "billing_address": "101 MG Road, Mumbai, MH 400001",
    }
    payload.update(overrides)
    res = client.post(
        f"/api/v1/businesses/{biz_id}/customers",
        headers=headers,
        json=payload,
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_decimal_invoice_calculations_intra_and_inter_state() -> None:
    # Intra-state with line discount + invoice discount + multiple GST slabs.
    intra = calculate_invoice_totals(
        items=[
            LineItemInput(
                description="Design Retainer",
                quantity=Decimal("2"),
                unit_price=Decimal("5000.00"),
                discount_amount=Decimal("1000.00"),
                tax_rate=Decimal("18"),
            ),
            LineItemInput(
                description="Print Materials",
                quantity=Decimal("1.5"),
                unit_price=Decimal("1000.00"),
                discount_amount=Decimal("0.00"),
                tax_rate=Decimal("12"),
            ),
        ],
        invoice_discount=Decimal("500.00"),
        is_inter_state=False,
        place_of_supply="27",
    )
    assert intra.subtotal == Decimal("11500.00")
    assert intra.line_discount_total == Decimal("1000.00")
    assert intra.invoice_discount_amount == Decimal("500.00")
    assert intra.discount_amount == Decimal("1500.00")
    assert intra.taxable_amount == Decimal("10000.00")
    assert intra.igst_amount == Decimal("0.00")
    assert intra.cgst_amount + intra.sgst_amount == intra.tax_amount
    assert intra.total_amount == intra.taxable_amount + intra.tax_amount

    # Inter-state uses IGST only (CGST = SGST = 0).
    inter = calculate_invoice_totals(
        items=[
            LineItemInput(
                description="Cloud Consulting",
                quantity=Decimal("1"),
                unit_price=Decimal("10000.00"),
                tax_rate=Decimal("18"),
            )
        ],
        is_inter_state=True,
        place_of_supply="29",
    )
    assert inter.igst_amount == Decimal("1800.00")
    assert inter.cgst_amount == Decimal("0.00")
    assert inter.sgst_amount == Decimal("0.00")
    assert inter.total_amount == Decimal("11800.00")


def test_calculation_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        calculate_invoice_totals(items=[])
    with pytest.raises(ValueError):
        calculate_invoice_totals(
            items=[
                LineItemInput(
                    description="Bad qty",
                    quantity=Decimal("0"),
                    unit_price=Decimal("100"),
                )
            ]
        )
    with pytest.raises(ValueError):
        calculate_invoice_totals(
            items=[
                LineItemInput(
                    description="Bad price",
                    quantity=Decimal("1"),
                    unit_price=Decimal("-50"),
                )
            ]
        )
    with pytest.raises(ValueError):
        calculate_invoice_totals(
            items=[
                LineItemInput(
                    description="Bad GST",
                    quantity=Decimal("1"),
                    unit_price=Decimal("100"),
                    tax_rate=Decimal("17"),
                )
            ]
        )
    with pytest.raises(ValueError):
        calculate_invoice_totals(
            items=[
                LineItemInput(
                    description="Over-discount",
                    quantity=Decimal("1"),
                    unit_price=Decimal("100"),
                    discount_amount=Decimal("150"),
                )
            ]
        )
    with pytest.raises(ValueError):
        calculate_invoice_totals(
            items=[
                LineItemInput(
                    description="Inv disc too high",
                    quantity=Decimal("1"),
                    unit_price=Decimal("100"),
                )
            ],
            invoice_discount=Decimal("101"),
        )


def test_customer_crud_search_filter_archive_and_balances(
    db_client: TestClient,
) -> None:
    biz_id, headers = _register_and_headers(
        db_client,
        email="cust@hisabflow.in",
        full_name="Owner One",
        business_name="Studio One",
        state_code="27",
    )

    c1 = _create_customer(
        db_client, biz_id, headers, name="Beta Retail", gstin="27AAPFU0939F1ZV", state_code="27"
    )
    c2 = _create_customer(
        db_client, biz_id, headers, name="Gamma Freelance", gstin=None, email="gamma@solo.in", state_code="29"
    )

    # Invalid GSTIN rejected.
    bad_gst = db_client.post(
        f"/api/v1/businesses/{biz_id}/customers",
        headers=headers,
        json={"name": "Bad GST Co", "gstin": "INVALID123"},
    )
    assert bad_gst.status_code == 422

    # Search by name.
    search_res = db_client.get(
        f"/api/v1/businesses/{biz_id}/customers?search=Gamma", headers=headers
    )
    assert search_res.status_code == 200
    assert [c["id"] for c in search_res.json()] == [c2["id"]]

    # Filter by GSTIN presence.
    gst_only = db_client.get(
        f"/api/v1/businesses/{biz_id}/customers?has_gstin=true", headers=headers
    )
    assert [c["id"] for c in gst_only.json()] == [c1["id"]]

    # Edit customer.
    upd = db_client.patch(
        f"/api/v1/businesses/{biz_id}/customers/{c1['id']}",
        headers=headers,
        json={"name": "Beta Retail Updated", "phone": "+919000000001"},
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Beta Retail Updated"

    # Archive & restore.
    arch = db_client.post(
        f"/api/v1/businesses/{biz_id}/customers/{c2['id']}/archive", headers=headers
    )
    assert arch.status_code == 200
    assert arch.json()["is_active"] is False

    active_list = db_client.get(
        f"/api/v1/businesses/{biz_id}/customers?status=active", headers=headers
    ).json()
    archived_list = db_client.get(
        f"/api/v1/businesses/{biz_id}/customers?status=archived", headers=headers
    ).json()
    assert [c["id"] for c in active_list] == [c1["id"]]
    assert [c["id"] for c in archived_list] == [c2["id"]]

    restore = db_client.post(
        f"/api/v1/businesses/{biz_id}/customers/{c2['id']}/restore", headers=headers
    )
    assert restore.status_code == 200
    assert restore.json()["is_active"] is True


def test_invoice_crud_server_totals_gst_lifecycle_and_pdf(
    db_client: TestClient, db_session: Session
) -> None:
    biz_id, headers = _register_and_headers(
        db_client,
        email="inv@hisabflow.in",
        full_name="Invoice Owner",
        business_name="Design Co",
        state_code="27",
    )
    intra_cust = _create_customer(db_client, biz_id, headers, name="Mumbai Client", state_code="27")
    inter_cust = _create_customer(
        db_client, biz_id, headers, name="Bengaluru Client", gstin=None, state_code="29"
    )

    today = date.today()
    next_num = db_client.get(
        f"/api/v1/businesses/{biz_id}/invoices/next-number", headers=headers
    )
    assert next_num.status_code == 200
    assert next_num.json()["invoice_number"].startswith(f"INV-{today.year}-0001")

    # Attempt to supply forged total_amount/subtotal in payload — backend MUST ignore them.
    create_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": intra_cust["id"],
            "issue_date": today.isoformat(),
            "due_date": (today + timedelta(days=15)).isoformat(),
            "discount_amount": "0",
            "subtotal": "1.00",
            "tax_amount": "0.00",
            "total_amount": "1.00",
            "status": "draft",
            "notes": "Thank you for your business.",
            "terms": "Net 15",
            "items": [
                {
                    "description": "Web App Development",
                    "hsn_sac_code": "998314",
                    "quantity": "2",
                    "unit_price": "10000.00",
                    "discount_amount": "2000.00",
                    "tax_rate": "18",
                }
            ],
        },
    )
    assert create_res.status_code == 201, create_res.text
    inv = create_res.json()
    inv_id = inv["id"]
    assert inv["invoice_number"] == f"INV-{today.year}-0001"
    assert Decimal(inv["subtotal"]) == Decimal("20000.00")
    assert Decimal(inv["discount_amount"]) == Decimal("2000.00")
    assert Decimal(inv["cgst_amount"]) == Decimal("1620.00")
    assert Decimal(inv["sgst_amount"]) == Decimal("1620.00")
    assert Decimal(inv["igst_amount"]) == Decimal("0.00")
    assert Decimal(inv["total_amount"]) == Decimal("21240.00")

    # Duplicate invoice number within the same business MUST return 409.
    dup_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": intra_cust["id"],
            "invoice_number": inv["invoice_number"],
            "issue_date": today.isoformat(),
            "items": [{"description": "Dup", "quantity": "1", "unit_price": "100", "tax_rate": "0"}],
        },
    )
    assert dup_res.status_code == 409

    # Inter-state customer produces IGST only.
    inter_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": inter_cust["id"],
            "issue_date": today.isoformat(),
            "status": "sent",
            "items": [{"description": "SEO Audit", "quantity": "1", "unit_price": "10000", "tax_rate": "18"}],
        },
    )
    assert inter_res.status_code == 201, inter_res.text
    inter_inv = inter_res.json()
    assert inter_inv["invoice_number"] == f"INV-{today.year}-0002"
    assert Decimal(inter_inv["igst_amount"]) == Decimal("1800.00")
    assert Decimal(inter_inv["cgst_amount"]) == Decimal("0.00")
    assert Decimal(inter_inv["sgst_amount"]) == Decimal("0.00")
    assert Decimal(inter_inv["total_amount"]) == Decimal("11800.00")

    # Sent invoice MUST have a synced GSTRecord.
    gst_rec = db_session.scalar(select(GSTRecord).where(GSTRecord.invoice_id == inter_inv["id"]))
    assert gst_rec is not None
    assert gst_rec.igst_amount == Decimal("1800.00")

    # Customer detail reflects real outstanding balance (ignores draft).
    cust_detail = db_client.get(
        f"/api/v1/businesses/{biz_id}/customers/{inter_cust['id']}", headers=headers
    ).json()
    assert Decimal(cust_detail["outstanding_balance"]) == Decimal("11800.00")
    assert len(cust_detail["invoices"]) == 1

    # Draft invoice CAN be edited.
    edit_res = db_client.patch(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}",
        headers=headers,
        json={"notes": "Updated draft note", "discount_amount": "1000.00"},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["notes"] == "Updated draft note"
    assert Decimal(edit_res.json()["discount_amount"]) == Decimal("3000.00")

    # Mark draft as SENT -> now finalized; editing or deleting MUST return 409.
    sent_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}/status",
        headers=headers,
        json={"status": "sent"},
    )
    assert sent_res.status_code == 200
    assert sent_res.json()["status"] == "sent"

    blocked_edit = db_client.patch(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}",
        headers=headers,
        json={"notes": "Tampered"},
    )
    assert blocked_edit.status_code == 409

    blocked_delete = db_client.delete(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}",
        headers=headers,
    )
    assert blocked_delete.status_code == 409

    # PDF generation (attachment + inline).
    pdf_res = db_client.get(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}/pdf", headers=headers
    )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert "attachment" in pdf_res.headers["content-disposition"]
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(pdf_res.content) > 1000

    inline_res = db_client.get(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}/pdf?inline=true", headers=headers
    )
    assert inline_res.status_code == 200
    assert "inline" in inline_res.headers["content-disposition"]

    # Mark PAID -> finalized terminal state cannot transition back to sent/draft/cancelled.
    paid_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}/status",
        headers=headers,
        json={"status": "paid"},
    )
    assert paid_res.status_code == 200
    assert Decimal(paid_res.json()["balance_due"]) == Decimal("0.00")

    reopen = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}/status",
        headers=headers,
        json={"status": "draft"},
    )
    assert reopen.status_code == 409

    # Audit history recorded all lifecycle events.
    actions = {entry["action"] for entry in paid_res.json()["audit_history"]}
    assert {"invoice.created", "invoice.updated", "invoice.status_changed"}.issubset(actions)

    # Draft invoice CAN be deleted.
    del_draft = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": intra_cust["id"],
            "issue_date": today.isoformat(),
            "status": "draft",
            "items": [{"description": "Temp item", "quantity": "1", "unit_price": "500", "tax_rate": "0"}],
        },
    ).json()
    del_res = db_client.delete(
        f"/api/v1/businesses/{biz_id}/invoices/{del_draft['id']}", headers=headers
    )
    assert del_res.status_code == 200
    assert db_session.get(Invoice, del_draft["id"]) is None


def test_invalid_invoice_payloads_rejected(db_client: TestClient) -> None:
    biz_id, headers = _register_and_headers(
        db_client, email="val@hisabflow.in", full_name="Val User", business_name="Val Biz"
    )
    cust = _create_customer(db_client, biz_id, headers)
    today = date.today()

    # Negative quantity.
    neg_qty = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "issue_date": today.isoformat(),
            "items": [{"description": "Bad", "quantity": "-2", "unit_price": "100", "tax_rate": "18"}],
        },
    )
    assert neg_qty.status_code == 422

    # Negative unit price.
    neg_price = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "issue_date": today.isoformat(),
            "items": [{"description": "Bad", "quantity": "1", "unit_price": "-10", "tax_rate": "18"}],
        },
    )
    assert neg_price.status_code == 422

    # Due date before issue date.
    bad_due = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "issue_date": today.isoformat(),
            "due_date": (today - timedelta(days=3)).isoformat(),
            "items": [{"description": "Bad due", "quantity": "1", "unit_price": "100", "tax_rate": "18"}],
        },
    )
    assert bad_due.status_code == 400


def test_invoice_and_pdf_business_isolation(db_client: TestClient) -> None:
    biz_a, headers_a = _register_and_headers(
        db_client, email="iso_a@hisabflow.in", full_name="Alice", business_name="Alpha Biz"
    )
    biz_b, headers_b = _register_and_headers(
        db_client, email="iso_b@hisabflow.in", full_name="Bob", business_name="Beta Biz"
    )
    cust_a = _create_customer(db_client, biz_a, headers_a, name="Alice Client")
    inv_a = db_client.post(
        f"/api/v1/businesses/{biz_a}/invoices",
        headers=headers_a,
        json={
            "customer_id": cust_a["id"],
            "issue_date": date.today().isoformat(),
            "items": [{"description": "Secret Work", "quantity": "1", "unit_price": "5000", "tax_rate": "18"}],
        },
    ).json()

    # Bob cannot read, edit, delete, or download PDF of Alice's invoice.
    assert db_client.get(f"/api/v1/businesses/{biz_a}/invoices", headers=headers_b).status_code == 403
    assert db_client.get(f"/api/v1/businesses/{biz_a}/invoices/{inv_a['id']}", headers=headers_b).status_code == 403
    assert db_client.get(f"/api/v1/businesses/{biz_a}/invoices/{inv_a['id']}/pdf", headers=headers_b).status_code == 403
    assert (
        db_client.patch(
            f"/api/v1/businesses/{biz_a}/invoices/{inv_a['id']}",
            headers=headers_b,
            json={"notes": "Evil"},
        ).status_code
        == 403
    )

    # Bob also cannot reference Alice's customer inside Bob's own business.
    cross_ref = db_client.post(
        f"/api/v1/businesses/{biz_b}/invoices",
        headers=headers_b,
        json={
            "customer_id": cust_a["id"],
            "issue_date": date.today().isoformat(),
            "items": [{"description": "Cross Tenant", "quantity": "1", "unit_price": "100", "tax_rate": "0"}],
        },
    )
    assert cross_ref.status_code == 404
