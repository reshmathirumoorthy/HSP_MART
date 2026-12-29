from conftest import login, make_user, sql


def _request_otp(client, identifier):
    r = client.post("/api/auth/otp", json={"identifier": identifier})
    assert r.status_code == 200, r.text
    return r.json()


def _verify(client, identifier, code):
    return client.post("/api/auth/verify", json={"identifier": identifier, "code": code})


def test_verify_replaces_previous_session_and_revokes_old_cookie():
    franchise_client = login(make_user("franchise"))
    old_cookie = franchise_client.cookies.get("hsp_session")
    assert old_cookie
    me = franchise_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "franchise"

    admin_email = make_user("hsp_admin")
    issued = _request_otp(franchise_client, admin_email)
    verified = _verify(franchise_client, admin_email, issued["devCode"])
    assert verified.status_code == 200
    assert verified.json()["role"] == "hsp_admin"

    me_after = franchise_client.get("/api/auth/me")
    assert me_after.status_code == 200
    assert me_after.json()["role"] == "hsp_admin"
    assert me_after.json()["email"] == admin_email

    # The previous account's session cookie must no longer authenticate.
    franchise_client.cookies.clear()
    franchise_client.cookies.set("hsp_session", old_cookie)
    old_me = franchise_client.get("/api/auth/me")
    assert old_me.status_code == 401


def test_franchise_account_denied_admin_api_access():
    franchise_client = login(make_user("franchise"))
    me = franchise_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "franchise"

    denied = franchise_client.get("/api/admin/dashboard")
    assert denied.status_code == 403


def test_staff_accounts_can_access_permitted_admin_pages():
    admin_client = login(make_user("hsp_admin"))
    admin_me = admin_client.get("/api/auth/me")
    assert admin_me.status_code == 200
    assert admin_me.json()["role"] == "hsp_admin"
    assert admin_client.get("/api/admin/dashboard").status_code == 200

    finance_client = login(make_user("hsp_finance"))
    finance_me = finance_client.get("/api/auth/me")
    assert finance_me.status_code == 200
    assert finance_me.json()["role"] == "hsp_finance"
    assert finance_client.get("/api/admin/franchise/applications").status_code == 200


def test_dev_otp_accepted_for_same_normalized_email(anon):
    raw_email = "  ADMIN.User@HSP.TEST  "
    normalized = "admin.user@hsp.test"
    issued = _request_otp(anon, raw_email)
    assert issued["identifier"] == normalized
    assert issued.get("devCode")

    verified = _verify(anon, raw_email, issued["devCode"])
    assert verified.status_code == 200
    assert verified.json()["role"] == "customer"

    me = anon.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == normalized


def test_wrong_otp_rejected(anon):
    email = make_user("customer")
    issued = _request_otp(anon, email)
    bad = "000000" if issued["devCode"] != "000000" else "999999"
    rejected = _verify(anon, email, bad)
    assert rejected.status_code == 400
    assert rejected.json().get("detail") == "That code is incorrect or has expired."


def test_expired_otp_rejected(anon):
    email = make_user("customer")
    issued = _request_otp(anon, email)
    sql(
        """
        update otp_codes
        set expires_at = now() - interval '1 minute'
        where identifier = :i and consumed_at is null
        """,
        i=email,
    )
    rejected = _verify(anon, email, issued["devCode"])
    assert rejected.status_code == 400
    assert rejected.json().get("detail") == "That code is incorrect or has expired."


def test_new_otp_request_makes_previous_code_unusable(anon):
    email = make_user("customer")
    first = _request_otp(anon, email)
    second = _request_otp(anon, email)
    assert second.get("devCode")
    assert second["devCode"] != first["devCode"] or first["devCode"] == second["devCode"]

    # verify_otp selects the latest unconsumed, unexpired code for the identifier.
    old_rejected = _verify(anon, email, first["devCode"])
    # If by extreme randomness codes collide, the latest row is still the active challenge;
    # accept only when the old code equals the latest code.
    if first["devCode"] == second["devCode"]:
        assert old_rejected.status_code == 200
    else:
        assert old_rejected.status_code == 400

        accepted = _verify(anon, email, second["devCode"])
        assert accepted.status_code == 200


def test_invalid_otp_does_not_revoke_current_session(anon):
    franchise_email = make_user("franchise")
    franchise_login = login(franchise_email)
    before_cookie = franchise_login.cookies.get("hsp_session")
    assert before_cookie
    assert franchise_login.get("/api/auth/me").json()["role"] == "franchise"

    admin_email = make_user("hsp_admin")
    issued = _request_otp(franchise_login, admin_email)
    bad = "000000" if issued["devCode"] != "000000" else "999999"
    rejected = _verify(franchise_login, admin_email, bad)
    assert rejected.status_code == 400

    me = franchise_login.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "franchise"


def test_successful_verify_returns_db_backed_role(anon):
    admin_email = make_user("hsp_admin")
    issued = _request_otp(anon, admin_email)
    verified = _verify(anon, admin_email, issued["devCode"])
    assert verified.status_code == 200
    assert verified.json()["role"] == "hsp_admin"
    me = anon.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "hsp_admin"
    assert me.json()["email"] == admin_email
