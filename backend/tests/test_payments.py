from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Transaction
from app.models.enums import TransactionType


def _setup_biz_customer_invoice(
    client: TestClient,
    *,
    email: str,
    business_name: str,
    customer_phone: str | None = "9876543210",
    status: str = "sent",
    unit_price: str = "10000.00",
    tax_rate: str = "18",
    due_offset_days: int = 15,
) -> tuple[str, dict[str, str], dict, dict]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Pay Owner",
            "business_name": business_name,
            "email": email,
            "password": "StrongPassword1",
        },
    )
    assert reg.status_code == 201, reg.text
    biz_id = reg.json()["active_business"]["id"]
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    cust = client.post(
        f"/api/v1/businesses/{biz_id}/customers",
        headers=headers,
        json={
            "name": "Payment Client",
            "phone": customer_phone,
            "email": "client@pay.in",
            "state_code": "27",
        },
    ).json()

    today = date.today()
    inv = client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "issue_date": (today - timedelta(days=20)).isoformat(),
            "due_date": (today + timedelta(days=due_offset_days)).isoformat(),
            "status": status,
            "items": [
                {
                    "description": "Development Sprint",
                    "quantity": "1",
                    "unit_price": unit_price,
                    "tax_rate": tax_rate,
                }
            ],
        },
    )
    assert inv.status_code == 201, inv.text
    return biz_id, headers, cust, inv.json()


def test_partial_multiple_and_full_payments_with_receipts(
    db_client: TestClient, db_session: Session
) -> None:
    biz_id, headers, cust, inv = _setup_biz_customer_invoice(
        db_client,
        email="pay1@hisabflow.in",
        business_name="Pay Flow Studio",
        unit_price="10000.00",
        tax_rate="18",  # Total = 11800.00
    )
    inv_id = inv["id"]
    assert Decimal(inv["total_amount"]) == Decimal("11800.00")

    today = date.today().isoformat()

    # 1. Partial payment #1 (UPI)
    p1_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": inv_id,
            "amount": "5000.00",
            "payment_date": today,
            "method": "upi",
            "reference_number": "UPI-001",
            "idempotency_key": "idem-key-0001",
        },
    )
    assert p1_res.status_code == 201, p1_res.text
    p1 = p1_res.json()
    assert p1["receipt_number"].startswith(f"RCP-{date.today().year}-0001")
    assert p1["invoice_status"] == "partially_paid"
    assert Decimal(p1["invoice_balance_due"]) == Decimal("6800.00")

    # 2. Partial payment #2 (Cash)
    p2_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": inv_id,
            "amount": "1800.00",
            "payment_date": today,
            "method": "cash",
            "reference_number": "CASH-001",
            "idempotency_key": "idem-key-0002",
        },
    )
    assert p2_res.status_code == 201, p2_res.text
    p2 = p2_res.json()
    assert p2["receipt_number"].endswith("-0002")
    assert p2["invoice_status"] == "partially_paid"
    assert Decimal(p2["invoice_balance_due"]) == Decimal("5000.00")

    # 3. Full settlement payment #3 (Bank Transfer)
    p3_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": inv_id,
            "amount": "5000.00",
            "payment_date": today,
            "method": "bank_transfer",
            "reference_number": "NEFT-001",
            "idempotency_key": "idem-key-0003",
        },
    )
    assert p3_res.status_code == 201, p3_res.text
    p3 = p3_res.json()
    assert p3["invoice_status"] == "paid"
    assert Decimal(p3["invoice_balance_due"]) == Decimal("0.00")

    # Verify linked Transaction entries in DB
    txns = db_session.scalars(
        select(Transaction).where(Transaction.business_id == biz_id)
    ).all()
    assert len(txns) == 3
    assert all(t.transaction_type == TransactionType.CREDIT for t in txns)
    assert sum(t.amount for t in txns) == Decimal("11800.00")

    # Verify Payment Receipt PDF
    receipt_pdf = db_client.get(
        f"/api/v1/businesses/{biz_id}/payments/{p1['id']}/receipt/pdf", headers=headers
    )
    assert receipt_pdf.status_code == 200
    assert receipt_pdf.headers["content-type"] == "application/pdf"
    assert receipt_pdf.content.startswith(b"%PDF-")

    # Verify Invoice PDF (now includes saved payment history)
    inv_pdf = db_client.get(
        f"/api/v1/businesses/{biz_id}/invoices/{inv_id}/pdf", headers=headers
    )
    assert inv_pdf.status_code == 200
    assert inv_pdf.content.startswith(b"%PDF-")
    assert len(inv_pdf.content) > 1500

    # Verify Customer Statement JSON & PDF
    stmt_res = db_client.get(
        f"/api/v1/businesses/{biz_id}/customers/{cust['id']}/statement", headers=headers
    )
    assert stmt_res.status_code == 200
    stmt = stmt_res.json()
    assert Decimal(stmt["total_invoiced"]) == Decimal("11800.00")
    assert Decimal(stmt["total_paid"]) == Decimal("11800.00")
    assert Decimal(stmt["outstanding_balance"]) == Decimal("0.00")
    assert len(stmt["rows"]) == 4  # 1 invoice + 3 payments

    stmt_pdf = db_client.get(
        f"/api/v1/businesses/{biz_id}/customers/{cust['id']}/statement/pdf", headers=headers
    )
    assert stmt_pdf.status_code == 200
    assert stmt_pdf.headers["content-type"] == "application/pdf"
    assert stmt_pdf.content.startswith(b"%PDF-")


def test_duplicate_overpayment_draft_and_cancelled_guards(
    db_client: TestClient,
) -> None:
    biz_id, headers, cust, sent_inv = _setup_biz_customer_invoice(
        db_client,
        email="guard@hisabflow.in",
        business_name="Guard Biz",
        unit_price="1000.00",
        tax_rate="0",
    )
    today = date.today().isoformat()

    # Overpayment rejected
    over_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": sent_inv["id"],
            "amount": "1500.00",
            "payment_date": today,
            "method": "upi",
        },
    )
    assert over_res.status_code == 400

    # First valid partial payment
    ok_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": sent_inv["id"],
            "amount": "400.00",
            "payment_date": today,
            "method": "upi",
            "reference_number": "DUP-REF-1",
            "idempotency_key": "unique-idem-1234",
        },
    )
    assert ok_res.status_code == 201

    # Duplicate idempotency_key rejected
    dup_idem = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": sent_inv["id"],
            "amount": "100.00",
            "payment_date": today,
            "method": "cash",
            "idempotency_key": "unique-idem-1234",
        },
    )
    assert dup_idem.status_code == 409

    # Duplicate reference_number on same invoice rejected
    dup_ref = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": sent_inv["id"],
            "amount": "100.00",
            "payment_date": today,
            "method": "upi",
            "reference_number": "DUP-REF-1",
        },
    )
    assert dup_ref.status_code == 409

    # Draft invoice rejects payments
    draft_inv = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "issue_date": today,
            "status": "draft",
            "items": [{"description": "Draft", "quantity": "1", "unit_price": "500", "tax_rate": "0"}],
        },
    ).json()
    draft_pay = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": draft_inv["id"],
            "amount": "100.00",
            "payment_date": today,
            "method": "cash",
        },
    )
    assert draft_pay.status_code == 409

    # Cancelled invoice rejects payments
    db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices/{draft_inv['id']}/status",
        headers=headers,
        json={"status": "cancelled"},
    )
    cancel_pay = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": draft_inv["id"],
            "amount": "100.00",
            "payment_date": today,
            "method": "cash",
        },
    )
    assert cancel_pay.status_code == 409


def test_void_payment_reverses_balance_and_blocks_hard_delete(
    db_client: TestClient, db_session: Session
) -> None:
    biz_id, headers, _cust, inv = _setup_biz_customer_invoice(
        db_client,
        email="void@hisabflow.in",
        business_name="Void Studio",
        unit_price="2000.00",
        tax_rate="0",
    )
    today = date.today().isoformat()
    pay = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": inv["id"],
            "amount": "2000.00",
            "payment_date": today,
            "method": "card",
        },
    ).json()
    assert pay["invoice_status"] == "paid"

    # Hard DELETE is blocked
    del_res = db_client.delete(
        f"/api/v1/businesses/{biz_id}/payments/{pay['id']}", headers=headers
    )
    assert del_res.status_code == 409

    # Void payment with reason reverses invoice back to SENT with full balance due
    void_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments/{pay['id']}/void",
        headers=headers,
        json={"reason": "Card chargeback reversed"},
    )
    assert void_res.status_code == 200
    voided = void_res.json()
    assert voided["is_voided"] is True
    assert voided["invoice_status"] == "sent"
    assert Decimal(voided["invoice_balance_due"]) == Decimal("2000.00")

    # Double void rejected
    assert (
        db_client.post(
            f"/api/v1/businesses/{biz_id}/payments/{pay['id']}/void",
            headers=headers,
            json={"reason": "Again"},
        ).status_code
        == 409
    )

    # Confirm compensating DEBIT transaction and audit log exist
    debits = db_session.scalars(
        select(Transaction).where(
            Transaction.business_id == biz_id,
            Transaction.transaction_type == TransactionType.DEBIT,
        )
    ).all()
    assert len(debits) == 1
    assert debits[0].amount == Decimal("2000.00")

    audit_actions = {
        a.action
        for a in db_session.scalars(
            select(AuditLog).where(AuditLog.business_id == biz_id)
        ).all()
    }
    assert "payment.voided" in audit_actions


def test_overdue_summary_search_filter_whatsapp_and_isolation(
    db_client: TestClient,
) -> None:
    biz_a, headers_a, _cust_a, overdue_inv = _setup_biz_customer_invoice(
        db_client,
        email="wa_a@hisabflow.in",
        business_name="Alpha Digital",
        customer_phone="9876543210",
        unit_price="5000.00",
        tax_rate="18",
        due_offset_days=-5,  # Overdue by 5 days
    )
    biz_b, headers_b, _cust_b, _inv_b = _setup_biz_customer_invoice(
        db_client,
        email="wa_b@hisabflow.in",
        business_name="Beta Digital",
        customer_phone=None,
    )

    # Summary identifies overdue invoice
    summary = db_client.get(
        f"/api/v1/businesses/{biz_a}/payments/summary", headers=headers_a
    ).json()
    assert summary["overdue_count"] == 1
    assert Decimal(summary["overdue_amount"]) == Decimal("5900.00")
    assert summary["overdue_invoices"][0]["days_overdue"] >= 5

    # WhatsApp reminder link for valid Indian phone
    wa_res = db_client.get(
        f"/api/v1/businesses/{biz_a}/invoices/{overdue_inv['id']}/whatsapp-reminder",
        headers=headers_a,
    )
    assert wa_res.status_code == 200
    wa = wa_res.json()
    assert wa["whatsapp_url"].startswith("https://wa.me/919876543210?text=")
    assert wa["is_overdue"] is True
    assert wa["delivery_status"] == "not_sent_link_only"
    assert "does not automatically send" in wa["disclaimer"]

    # Record a payment and verify search/method filter
    db_client.post(
        f"/api/v1/businesses/{biz_a}/payments",
        headers=headers_a,
        json={
            "invoice_id": overdue_inv["id"],
            "amount": "1000.00",
            "payment_date": date.today().isoformat(),
            "method": "other",
            "reference_number": "MISC-777",
        },
    )
    filtered = db_client.get(
        f"/api/v1/businesses/{biz_a}/payments?method=other&search=MISC-777",
        headers=headers_a,
    ).json()
    assert len(filtered) == 1
    assert Decimal(filtered[0]["amount"]) == Decimal("1000.00")

    # Cross-business isolation: Beta cannot read Alpha's payments or reminders
    assert db_client.get(f"/api/v1/businesses/{biz_a}/payments", headers=headers_b).status_code == 403
    assert db_client.get(f"/api/v1/businesses/{biz_a}/payments/summary", headers=headers_b).status_code == 403
    assert (
        db_client.get(
            f"/api/v1/businesses/{biz_a}/invoices/{overdue_inv['id']}/whatsapp-reminder",
            headers=headers_b,
        ).status_code
        == 403
    )
    assert (
        db_client.post(
            f"/api/v1/businesses/{biz_b}/payments",
            headers=headers_b,
            json={
                "invoice_id": overdue_inv["id"],
                "amount": "100.00",
                "payment_date": date.today().isoformat(),
                "method": "upi",
            },
        ).status_code
        == 404
    )
