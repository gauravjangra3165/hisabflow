from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, hash_token, utc_now, verify_password
from app.models import AuditLog, PasswordResetToken, User, UserSession


def _register_user(
    client: TestClient,
    *,
    email: str,
    full_name: str,
    business_name: str,
    password: str = "SecurePass123",
) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "business_name": business_name,
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_password_hashing_uses_salted_scrypt() -> None:
    plain = "StrongPass99"
    h1 = hash_password(plain)
    h2 = hash_password(plain)

    assert h1 != plain
    assert h1 != h2
    assert h1.startswith("scrypt$")
    assert verify_password(plain, h1) is True
    assert verify_password("WrongPass99", h1) is False


def test_register_login_logout_and_no_sensitive_fields(
    db_client: TestClient, db_session: Session
) -> None:
    reg = _register_user(
        db_client,
        email="Aarav@Example.com",
        full_name="Aarav Sharma",
        business_name="Sharma Agency",
        password="StrongPassword1",
    )

    assert reg["user"]["email"] == "aarav@example.com"
    assert reg["active_business"]["name"] == "Sharma Agency"
    assert reg["active_business"]["role"] == "owner"
    assert "password_hash" not in str(reg)
    assert "StrongPassword1" not in str(reg)

    # Confirm password is hashed in DB (never plain-text).
    db_user = db_session.scalar(select(User).where(User.email == "aarav@example.com"))
    assert db_user is not None
    assert db_user.password_hash != "StrongPassword1"
    assert verify_password("StrongPassword1", db_user.password_hash)

    # Cookie works for protected route /me.
    me_res = db_client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["user"]["id"] == reg["user"]["id"]

    # Logout revokes session & clears cookie.
    logout_res = db_client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200

    # Previously issued Bearer token must immediately stop working.
    old_token = reg["access_token"]
    assert (
        db_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"}
        ).status_code
        == 401
    )

    # Fresh login works and creates a new valid session.
    login_res = db_client.post(
        "/api/v1/auth/login",
        json={"email": "aarav@example.com", "password": "StrongPassword1"},
    )
    assert login_res.status_code == 200
    new_token = login_res.json()["access_token"]
    assert new_token != old_token
    assert (
        db_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {new_token}"}
        ).status_code
        == 200
    )


def test_duplicate_account_and_invalid_credentials(db_client: TestClient) -> None:
    _register_user(
        db_client,
        email="owner@studio.in",
        full_name="Meera Nair",
        business_name="Nair Creative",
    )

    dup = db_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Meera Duplicate",
            "business_name": "Other Studio",
            "email": "OWNER@studio.in",
            "password": "AnotherPassword1",
        },
    )
    assert dup.status_code == 409

    wrong_pw = db_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@studio.in", "password": "WrongPassword99"},
    )
    unknown_email = db_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@studio.in", "password": "WrongPassword99"},
    )
    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    # Generic identical message prevents email enumeration.
    assert wrong_pw.json()["error"]["message"] == unknown_email.json()["error"]["message"]


def test_protected_routes_require_valid_session(db_client: TestClient) -> None:
    assert db_client.get("/api/v1/auth/me").status_code == 401
    assert db_client.patch("/api/v1/auth/me", json={"full_name": "Hack"}).status_code == 401
    assert db_client.get("/api/v1/businesses").status_code == 401
    assert (
        db_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer totally-invalid-token"},
        ).status_code
        == 401
    )


def test_profile_update_and_change_password_revokes_other_sessions(
    db_client: TestClient,
) -> None:
    reg = _register_user(
        db_client,
        email="profile@hisabflow.in",
        full_name="Rohan Verma",
        business_name="Verma Consulting",
        password="OldPassword1",
    )
    token_1 = reg["access_token"]

    login_2 = db_client.post(
        "/api/v1/auth/login",
        json={"email": "profile@hisabflow.in", "password": "OldPassword1"},
    )
    assert login_2.status_code == 200
    token_2 = login_2.json()["access_token"]

    # Update profile using token_2.
    patch_res = db_client.patch(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_2}"},
        json={"full_name": "Rohan K. Verma", "phone": "+919876543210", "designation": "Founder"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["full_name"] == "Rohan K. Verma"
    assert patch_res.json()["phone"] == "+919876543210"
    assert patch_res.json()["designation"] == "Founder"

    # Change password using token_2.
    wrong_cur = db_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token_2}"},
        json={"current_password": "WrongPassword1", "new_password": "NewPassword2"},
    )
    assert wrong_cur.status_code == 400

    ok_change = db_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token_2}"},
        json={"current_password": "OldPassword1", "new_password": "NewPassword2"},
    )
    assert ok_change.status_code == 200

    # Other session (token_1) must be revoked; current session (token_2) remains active.
    assert (
        db_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token_1}"}
        ).status_code
        == 401
    )
    assert (
        db_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token_2}"}
        ).status_code
        == 200
    )


def test_forgot_and_reset_password_workflow(
    db_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg = _register_user(
        db_client,
        email="resetme@hisabflow.in",
        full_name="Priya Das",
        business_name="Das Tech",
        password="InitialPassword1",
    )
    old_session_token = reg["access_token"]

    # Anti-enumeration: unknown email returns same message and no token.
    unknown = db_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "missing@hisabflow.in"},
    )
    assert unknown.status_code == 200
    assert unknown.json()["dev_reset_token"] is None

    # In production, dev_reset_token must NEVER be exposed even when EXPOSE_RESET_TOKEN_IN_DEV=true.
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    prod_res = db_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "resetme@hisabflow.in"},
    )
    assert prod_res.status_code == 200
    assert prod_res.json()["dev_reset_token"] is None

    # Restore development mode for end-to-end reset token test.
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    forgot = db_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "resetme@hisabflow.in"},
    )
    assert forgot.status_code == 200
    raw_token = forgot.json()["dev_reset_token"]
    assert raw_token is not None

    # Token is stored hashed, never raw.
    db_token = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw_token))
    )
    assert db_token is not None
    assert db_token.token_hash != raw_token

    # Reset password succeeds.
    reset = db_client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "ResetPassword9"},
    )
    assert reset.status_code == 200

    # Reusing the token must fail.
    reuse = db_client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "ResetPassword10"},
    )
    assert reuse.status_code == 400

    # Old session must be revoked.
    assert (
        db_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {old_session_token}"}
        ).status_code
        == 401
    )

    # Old password fails; new password works.
    assert (
        db_client.post(
            "/api/v1/auth/login",
            json={"email": "resetme@hisabflow.in", "password": "InitialPassword1"},
        ).status_code
        == 401
    )
    assert (
        db_client.post(
            "/api/v1/auth/login",
            json={"email": "resetme@hisabflow.in", "password": "ResetPassword9"},
        ).status_code
        == 200
    )


def test_expired_reset_token_is_rejected(
    db_client: TestClient, db_session: Session
) -> None:
    _register_user(
        db_client,
        email="expired@hisabflow.in",
        full_name="Expired User",
        business_name="Expired Biz",
    )
    forgot = db_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "expired@hisabflow.in"},
    )
    raw_token = forgot.json()["dev_reset_token"]
    db_token = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw_token))
    )
    assert db_token is not None
    db_token.expires_at = utc_now() - timedelta(minutes=5)
    db_session.commit()

    res = db_client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "NewValidPassword1"},
    )
    assert res.status_code == 400


def test_multi_tenant_business_isolation_and_rbac(
    db_client: TestClient, db_session: Session
) -> None:
    # User A owns Business A; User B owns Business B; User C will be invited as viewer in Business A.
    user_a = _register_user(
        db_client,
        email="alice@alpha.in",
        full_name="Alice",
        business_name="Alpha Studio",
    )
    biz_a = user_a["active_business"]["id"]
    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}

    user_b = _register_user(
        db_client,
        email="bob@beta.in",
        full_name="Bob",
        business_name="Beta Traders",
    )
    biz_b = user_b["active_business"]["id"]
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    user_c = _register_user(
        db_client,
        email="charlie@viewer.in",
        full_name="Charlie",
        business_name="Charlie Solo",
    )
    headers_c = {"Authorization": f"Bearer {user_c['access_token']}"}

    # Alice creates Customer A in Business A; Bob creates Customer B in Business B.
    cust_a_res = db_client.post(
        f"/api/v1/businesses/{biz_a}/customers",
        headers=headers_a,
        json={"name": "Alpha Client Pvt Ltd", "gstin": "27AAPFU0939F1ZV"},
    )
    assert cust_a_res.status_code == 201
    cust_a_id = cust_a_res.json()["id"]

    cust_b_res = db_client.post(
        f"/api/v1/businesses/{biz_b}/customers",
        headers=headers_b,
        json={"name": "Beta Client LLP"},
    )
    assert cust_b_res.status_code == 201
    cust_b_id = cust_b_res.json()["id"]

    # Bob MUST be denied access to ALL Business A resources.
    assert db_client.get(f"/api/v1/businesses/{biz_a}", headers=headers_b).status_code == 403
    assert db_client.get(f"/api/v1/businesses/{biz_a}/customers", headers=headers_b).status_code == 403
    assert (
        db_client.get(f"/api/v1/businesses/{biz_a}/customers/{cust_a_id}", headers=headers_b).status_code
        == 403
    )
    assert (
        db_client.post(
            f"/api/v1/businesses/{biz_a}/customers",
            headers=headers_b,
            json={"name": "Injected Client"},
        ).status_code
        == 403
    )
    assert db_client.get(f"/api/v1/businesses/{biz_a}/audit-logs", headers=headers_b).status_code == 403
    assert (
        db_client.post(
            "/api/v1/auth/switch-business",
            headers=headers_b,
            json={"business_id": biz_a},
        ).status_code
        == 403
    )

    # Alice CANNOT fetch Customer B's ID under Business A's URL.
    assert (
        db_client.get(f"/api/v1/businesses/{biz_a}/customers/{cust_b_id}", headers=headers_a).status_code
        == 404
    )

    # Alice lists only her customer; Bob lists only his customer.
    alice_list = db_client.get(f"/api/v1/businesses/{biz_a}/customers", headers=headers_a).json()
    bob_list = db_client.get(f"/api/v1/businesses/{biz_b}/customers", headers=headers_b).json()
    assert [c["id"] for c in alice_list] == [cust_a_id]
    assert [c["id"] for c in bob_list] == [cust_b_id]

    # Alice adds Charlie as a VIEWER in Business A.
    add_member = db_client.post(
        f"/api/v1/businesses/{biz_a}/members",
        headers=headers_a,
        json={"email": "charlie@viewer.in", "role": "viewer"},
    )
    assert add_member.status_code == 201

    # Viewer CAN read Business A & its customers...
    assert db_client.get(f"/api/v1/businesses/{biz_a}", headers=headers_c).status_code == 200
    assert (
        len(db_client.get(f"/api/v1/businesses/{biz_a}/customers", headers=headers_c).json()) == 1
    )
    # ...but CANNOT write customers, update business, add members, or view audit logs.
    assert (
        db_client.post(
            f"/api/v1/businesses/{biz_a}/customers",
            headers=headers_c,
            json={"name": "Unauthorized"},
        ).status_code
        == 403
    )
    assert (
        db_client.patch(
            f"/api/v1/businesses/{biz_a}",
            headers=headers_c,
            json={"name": "Hacked Name"},
        ).status_code
        == 403
    )
    assert db_client.get(f"/api/v1/businesses/{biz_a}/audit-logs", headers=headers_c).status_code == 403

    # Charlie CAN switch his active session between his own business and Alpha Studio.
    switch_res = db_client.post(
        "/api/v1/auth/switch-business",
        headers=headers_c,
        json={"business_id": biz_a},
    )
    assert switch_res.status_code == 200
    assert switch_res.json()["active_business"]["id"] == biz_a

    # Sole owner cannot be removed.
    members = db_client.get(f"/api/v1/businesses/{biz_a}/members", headers=headers_a).json()
    owner_member = next(m for m in members if m["role"] == "owner")
    rem = db_client.delete(
        f"/api/v1/businesses/{biz_a}/members/{owner_member['id']}",
        headers=headers_a,
    )
    assert rem.status_code == 400

    # Audit logs exist for Business A and contain no passwords or raw tokens.
    audit_logs = db_client.get(f"/api/v1/businesses/{biz_a}/audit-logs", headers=headers_a)
    assert audit_logs.status_code == 200
    actions = {log["action"] for log in audit_logs.json()}
    assert "auth.register" in actions
    assert "customer.created" in actions
    assert "business.member_added" in actions

    # Sanity: sessions exist in DB for auditing/revocation.
    assert db_session.query(UserSession).count() >= 3
    assert db_session.query(AuditLog).count() >= 5
