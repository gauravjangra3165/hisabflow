from datetime import date
from decimal import Decimal
from io import BytesIO

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GSTRecord, Invoice, JournalEntry
from app.services.accounting import post_invoice_finalization


def _register_biz(
    client: TestClient, *, email: str, name: str, state_code: str = "27"
) -> tuple[str, dict[str, str]]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ledger Admin",
            "business_name": name,
            "email": email,
            "password": "StrongPassword1",
        },
    )
    assert res.status_code == 201, res.text
    biz_id = res.json()["active_business"]["id"]
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    client.patch(
        f"/api/v1/businesses/{biz_id}",
        headers=headers,
        json={"state_code": state_code},
    )
    return biz_id, headers


def test_full_double_entry_cycle_and_pnl_reports(
    db_client: TestClient, db_session: Session
) -> None:
    biz_id, headers = _register_biz(db_client, email="books@hisabflow.in", name="Books Studio")
    today = date.today().isoformat()

    # 1. Create Customer + Finalized Invoice: 10,000 + 18% GST = 11,800
    cust = db_client.post(
        f"/api/v1/businesses/{biz_id}/customers",
        headers=headers,
        json={"name": "Tech Client", "state_code": "27"},
    ).json()
    inv = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "issue_date": today,
            "status": "sent",
            "items": [
                {
                    "description": "SaaS Consulting",
                    "quantity": "1",
                    "unit_price": "10000.00",
                    "tax_rate": "18",
                }
            ],
        },
    ).json()
    assert Decimal(inv["total_amount"]) == Decimal("11800.00")

    # Idempotency check: calling post_invoice_finalization again MUST NOT double-count!
    inv_obj = db_session.get(Invoice, inv["id"])
    assert inv_obj is not None
    je_first = post_invoice_finalization(db_session, invoice=inv_obj)
    je_second = post_invoice_finalization(db_session, invoice=inv_obj)
    assert je_first is not None and je_second is not None
    assert je_first.id == je_second.id
    inv_entries = db_session.scalars(
        select(JournalEntry).where(
            JournalEntry.business_id == biz_id,
            JournalEntry.source_type == "invoice",
            JournalEntry.source_id == inv["id"],
        )
    ).all()
    assert len(inv_entries) == 1

    # 2. Record partial payment of 6,000 (UPI)
    pay = db_client.post(
        f"/api/v1/businesses/{biz_id}/payments",
        headers=headers,
        json={
            "invoice_id": inv["id"],
            "amount": "6000.00",
            "payment_date": today,
            "method": "upi",
        },
    ).json()
    assert pay["invoice_status"] == "partially_paid"

    # Attempting to cancel an invoice with active payments MUST be rejected (409)
    bad_cancel = db_client.post(
        f"/api/v1/businesses/{biz_id}/invoices/{inv['id']}/status",
        headers=headers,
        json={"status": "cancelled"},
    )
    assert bad_cancel.status_code == 409

    # 3. Create Vendor + COGS Expense (2,000 + 18% GST = 2,360, ITC eligible, Paid)
    vendor = db_client.post(
        f"/api/v1/businesses/{biz_id}/vendors",
        headers=headers,
        json={"name": "Cloud Vendor", "gstin": "27AAPFU0939F1ZV"},
    ).json()
    cogs_exp = db_client.post(
        f"/api/v1/businesses/{biz_id}/expenses",
        headers=headers,
        json={
            "expense_date": today,
            "category": "Cost of Goods Sold",
            "description": "Server hosting for client",
            "vendor_id": vendor["id"],
            "amount": "2000.00",
            "tax_rate": "18",
            "is_itc_eligible": True,
            "is_cogs": True,
            "payment_method": "bank_transfer",
            "status": "paid",
        },
    )
    assert cogs_exp.status_code == 201, cogs_exp.text
    cogs_data = cogs_exp.json()
    assert Decimal(cogs_data["total_amount"]) == Decimal("2360.00")
    assert Decimal(cogs_data["cgst_amount"]) == Decimal("180.00")

    # 4. Operating Expense (1,000, no GST, Unpaid AP)
    op_exp = db_client.post(
        f"/api/v1/businesses/{biz_id}/expenses",
        headers=headers,
        json={
            "expense_date": today,
            "category": "Office & Rent",
            "description": "Coworking desk",
            "vendor_id": vendor["id"],
            "amount": "1000.00",
            "tax_rate": "0",
            "is_itc_eligible": False,
            "is_cogs": False,
            "payment_method": "bank_transfer",
            "status": "recorded",
        },
    ).json()

    # Verify Financial Summary / P&L & Trial Balance
    summary = db_client.get(
        f"/api/v1/businesses/{biz_id}/bookkeeping/summary", headers=headers
    ).json()
    assert summary["is_balanced"] is True
    assert Decimal(summary["trial_balance_debits"]) == Decimal(summary["trial_balance_credits"])
    assert Decimal(summary["revenue"]) == Decimal("10000.00")
    assert Decimal(summary["cogs"]) == Decimal("2000.00")
    assert Decimal(summary["gross_profit"]) == Decimal("8000.00")
    assert Decimal(summary["operating_expenses"]) == Decimal("1000.00")
    assert Decimal(summary["total_expenses"]) == Decimal("3000.00")
    assert Decimal(summary["net_profit"]) == Decimal("7000.00")
    assert Decimal(summary["monthly_expenses"]) == Decimal("3000.00")

    # Verify Account Balances specifically
    accts = {a["code"]: Decimal(a["balance"]) for a in summary["account_balances"]}
    assert accts["1010"] == Decimal("3640.00")  # 6000 in - 2360 out
    assert accts["1100"] == Decimal("5800.00")  # 11800 AR - 6000 paid
    assert accts["2000"] == Decimal("1000.00")  # unpaid coworking desk AP
    assert accts["2100"] == Decimal("900.00")   # output CGST
    assert accts["1200"] == Decimal("180.00")   # input CGST ITC

    # Verify Vendor & Customer Balances endpoints
    cust_bal = db_client.get(
        f"/api/v1/businesses/{biz_id}/bookkeeping/customer-balances", headers=headers
    ).json()
    assert len(cust_bal) == 1
    assert Decimal(cust_bal[0]["balance"]) == Decimal("5800.00")

    vend_bal = db_client.get(
        f"/api/v1/businesses/{biz_id}/bookkeeping/vendor-balances", headers=headers
    ).json()
    assert len(vend_bal) == 1
    assert Decimal(vend_bal[0]["balance"]) == Decimal("1000.00")

    # Verify Sub-Ledgers
    for lt in ("sales", "purchases", "expenses", "payments"):
        rows = db_client.get(
            f"/api/v1/businesses/{biz_id}/bookkeeping/ledgers/{lt}", headers=headers
        ).json()
        assert len(rows) >= 1

    # Mark unpaid op_exp paid -> AP drops to 0, bank drops by 1,000
    paid_op = db_client.post(
        f"/api/v1/businesses/{biz_id}/expenses/{op_exp['id']}/mark-paid",
        headers=headers,
        json={"paid_at": today, "payment_method": "upi"},
    )
    assert paid_op.status_code == 200
    summary_after_pay = db_client.get(
        f"/api/v1/businesses/{biz_id}/bookkeeping/summary", headers=headers
    ).json()
    assert summary_after_pay["is_balanced"] is True
    accts_after = {a["code"]: Decimal(a["balance"]) for a in summary_after_pay["account_balances"]}
    assert accts_after["2000"] == Decimal("0.00")
    assert accts_after["1010"] == Decimal("2640.00")


def test_expense_edit_correction_archive_and_receipts(
    db_client: TestClient, db_session: Session
) -> None:
    biz_id, headers = _register_biz(db_client, email="exp@hisabflow.in", name="Expense Co")
    today = date.today().isoformat()

    exp = db_client.post(
        f"/api/v1/businesses/{biz_id}/expenses",
        headers=headers,
        json={
            "expense_date": today,
            "category": "Software & Subscriptions",
            "description": "Design tool",
            "amount": "1000.00",
            "tax_rate": "18",
            "is_itc_eligible": True,
            "payment_method": "card",
            "status": "paid",
        },
    ).json()
    exp_id = exp["id"]

    # Edit/correct amount from 1,000 to 1,500 -> old JE reversed, new JE posted (no double-counting!)
    upd = db_client.patch(
        f"/api/v1/businesses/{biz_id}/expenses/{exp_id}",
        headers=headers,
        json={"amount": "1500.00", "correction_reason": "Annual tier upgrade"},
    )
    assert upd.status_code == 200
    assert Decimal(upd.json()["total_amount"]) == Decimal("1770.00")

    sum1 = db_client.get(
        f"/api/v1/businesses/{biz_id}/bookkeeping/summary", headers=headers
    ).json()
    assert sum1["is_balanced"] is True
    assert Decimal(sum1["total_expenses"]) == Decimal("1500.00")  # NOT 2500!

    # Upload valid receipt (PNG header) & download
    png_bytes = b"\x89PNG\r\n\x1a\nfake-receipt-data"
    upload_res = db_client.post(
        f"/api/v1/businesses/{biz_id}/expenses/{exp_id}/receipts",
        headers=headers,
        files={"file": ("bill.png", BytesIO(png_bytes), "image/png")},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["id"]

    dl = db_client.get(
        f"/api/v1/businesses/{biz_id}/expenses/{exp_id}/receipts/{doc_id}",
        headers=headers,
    )
    assert dl.status_code == 200
    assert dl.content == png_bytes

    # Unsupported file type rejected
    bad_upload = db_client.post(
        f"/api/v1/businesses/{biz_id}/expenses/{exp_id}/receipts",
        headers=headers,
        files={"file": ("script.exe", BytesIO(b"MZ"), "application/x-msdownload")},
    )
    assert bad_upload.status_code == 400

    # Archive expense -> reverses accounting entries & removes inward GST record
    arch = db_client.post(
        f"/api/v1/businesses/{biz_id}/expenses/{exp_id}/archive",
        headers=headers,
        json={"reason": "Duplicate bill"},
    )
    assert arch.status_code == 200
    assert arch.json()["is_archived"] is True

    sum2 = db_client.get(
        f"/api/v1/businesses/{biz_id}/bookkeeping/summary", headers=headers
    ).json()
    assert sum2["is_balanced"] is True
    assert Decimal(sum2["total_expenses"]) == Decimal("0.00")

    gst_left = db_session.scalar(select(GSTRecord).where(GSTRecord.expense_id == exp_id))
    assert gst_left is None


def test_manual_journal_entry_invoice_cancel_reversal_and_isolation(
    db_client: TestClient,
) -> None:
    biz_a, headers_a = _register_biz(db_client, email="bk_a@hisabflow.in", name="Alpha Books")
    biz_b, headers_b = _register_biz(db_client, email="bk_b@hisabflow.in", name="Beta Books")
    today = date.today().isoformat()

    accounts = db_client.get(
        f"/api/v1/businesses/{biz_a}/bookkeeping/accounts", headers=headers_a
    ).json()
    by_code = {a["code"]: a["id"] for a in accounts}

    # Unbalanced manual journal entry rejected
    unbalanced = db_client.post(
        f"/api/v1/businesses/{biz_a}/bookkeeping/journal-entries",
        headers=headers_a,
        json={
            "entry_date": today,
            "description": "Unbalanced test",
            "lines": [
                {"account_id": by_code["1010"], "debit": "1000.00", "credit": "0.00"},
                {"account_id": by_code["3000"], "debit": "0.00", "credit": "900.00"},
            ],
        },
    )
    assert unbalanced.status_code == 400

    # Balanced manual entry succeeds & can be reversed
    je = db_client.post(
        f"/api/v1/businesses/{biz_a}/bookkeeping/journal-entries",
        headers=headers_a,
        json={
            "entry_date": today,
            "description": "Owner capital infusion",
            "lines": [
                {"account_id": by_code["1010"], "debit": "50000.00", "credit": "0.00"},
                {"account_id": by_code["3000"], "debit": "0.00", "credit": "50000.00"},
            ],
        },
    )
    assert je.status_code == 201
    je_id = je.json()["id"]

    rev = db_client.post(
        f"/api/v1/businesses/{biz_a}/bookkeeping/journal-entries/{je_id}/reverse",
        headers=headers_a,
        json={"reason": "Recorded in wrong month"},
    )
    assert rev.status_code == 200
    assert rev.json()["reverses_entry_id"] == je_id

    # Cancel finalized invoice (no payments) reverses revenue back to 0
    cust = db_client.post(
        f"/api/v1/businesses/{biz_a}/customers",
        headers=headers_a,
        json={"name": "Cancel Client", "state_code": "27"},
    ).json()
    inv = db_client.post(
        f"/api/v1/businesses/{biz_a}/invoices",
        headers=headers_a,
        json={
            "customer_id": cust["id"],
            "issue_date": today,
            "status": "sent",
            "items": [{"description": "Work", "quantity": "1", "unit_price": "4000", "tax_rate": "18"}],
        },
    ).json()
    db_client.post(
        f"/api/v1/businesses/{biz_a}/invoices/{inv['id']}/status",
        headers=headers_a,
        json={"status": "cancelled"},
    )
    summary = db_client.get(
        f"/api/v1/businesses/{biz_a}/bookkeeping/summary", headers=headers_a
    ).json()
    assert summary["is_balanced"] is True
    assert Decimal(summary["revenue"]) == Decimal("0.00")

    # Cross-business isolation on expenses, vendors, and bookkeeping
    assert db_client.get(f"/api/v1/businesses/{biz_a}/expenses", headers=headers_b).status_code == 403
    assert db_client.get(f"/api/v1/businesses/{biz_a}/vendors", headers=headers_b).status_code == 403
    assert (
        db_client.get(f"/api/v1/businesses/{biz_a}/bookkeeping/summary", headers=headers_b).status_code
        == 403
    )
    assert (
        db_client.get(
            f"/api/v1/businesses/{biz_a}/bookkeeping/journal-entries", headers=headers_b
        ).status_code
        == 403
    )
    # Using Alpha's account inside Beta's manual journal entry MUST fail
    cross_acct = db_client.post(
        f"/api/v1/businesses/{biz_b}/bookkeeping/journal-entries",
        headers=headers_b,
        json={
            "entry_date": today,
            "description": "Cross tenant hack",
            "lines": [
                {"account_id": by_code["1010"], "debit": "100.00", "credit": "0.00"},
                {"account_id": by_code["3000"], "debit": "0.00", "credit": "100.00"},
            ],
        },
    )
    assert cross_acct.status_code == 400
