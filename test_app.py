import io
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from app import FAILS, app, db, init_db, migrate
from seed_data import seed


@pytest.fixture
def client(tmp_path):
    FAILS.clear()
    app.config["DB"] = str(tmp_path / "t.db")
    with app.app_context():
        init_db()
    return app.test_client()


def post(c, url, **data):
    c.get("/login")
    with c.session_transaction() as s:
        data["csrf"] = s["csrf"]
    return c.post(url, data=data, follow_redirects=True)


def login(c, who):
    return post(c, "/login", username=who, password=who.replace("sharjah_staff", "sharjah") + "123")


def book(c, car, a, b):
    return post(c, "/", customer=1, vehicle=car, start=str(date.today() + timedelta(a)), finish=str(date.today() + timedelta(b)))


def sql(q):
    with app.app_context():
        r = db().execute(q).fetchone()
        db().commit()
        return r


def overdue(client):
    login(client, "manager")
    book(client, 1, 0, 2)
    sql("UPDATE bookings SET start=date('now','localtime','-4 day'), finish=date('now','localtime','-2 day')")


def damage(client):
    login(client, "manager")
    book(client, 1, 0, 2)
    post(client, "/bookings/1/return", mileage=20100, fuel="Full", condition="damaged", notes="Dent", confirm=1)


# --- Original 26 regression tests ---
def test_login_required(client): assert client.get("/").status_code == 302
def test_csrf_required(client): assert client.post("/login", data={}).status_code == 400
def test_staff_cannot_see_reports(client):
    login(client, "staff"); assert client.get("/reports").status_code == 403
def test_overlap_blocked_back_to_back_allowed(client):
    login(client, "staff")
    assert b"Booking saved" in book(client, 1, 1, 4).data
    assert b"already booked" in book(client, 1, 2, 5).data
    assert b"Booking saved" in book(client, 1, 4, 6).data
def test_service_due_blocked(client):
    login(client, "sharjah_staff"); assert b"due for service" in book(client, 3, 1, 2).data
def test_return_and_reports(client):
    login(client, "manager"); book(client, 1, 0, 2)
    assert b"cannot be lower" in post(client, "/bookings/1/return", mileage=1, fuel="Full", condition="safe", confirm=1).data
    assert b"Vehicle returned" in post(client, "/bookings/1/return", mileage=20100, fuel="Full", condition="safe", confirm=1).data
    assert b"240.0" in client.get("/reports").data
def test_ids_encrypted(client):
    with app.app_context():
        assert b"TEST-ID" not in db().execute("SELECT id_no FROM customers").fetchone()[0]
def test_overdue_car_cannot_be_rebooked(client):
    overdue(client); assert b"already booked" in book(client, 1, 1, 3).data
def test_late_fee(client):
    overdue(client); assert b"Late fee: AED 360.00" in post(client, "/bookings/1/return", mileage=20100, fuel="Full", condition="safe", confirm=1).data
def test_cancel_frees_car(client):
    login(client, "staff"); book(client, 1, 1, 4); post(client, "/bookings/1/cancel")
    assert b"Booking saved" in book(client, 1, 1, 4).data
def test_other_branch_staff_blocked(client):
    login(client, "staff"); book(client, 1, 1, 4); login(client, "sharjah_staff")
    assert post(client, "/bookings/1/cancel").status_code == 403
    assert b"valid future dates" in book(client, 1, 8, 9).data
def test_service_reset(client):
    login(client, "sharjah_staff"); post(client, "/vehicles/3/service", note="Full service")
    assert b"Booking saved" in book(client, 3, 1, 2).data
def test_id_view_manager_only_and_not_in_cookie(client):
    login(client, "staff"); assert client.get("/customers/1/pii").status_code == 403
    login(client, "manager"); assert b"TEST-ID-1" in client.get("/customers/1/pii").data
    with client.session_transaction() as s: assert "TEST-ID-1" not in str(dict(s))
    assert sql("SELECT 1 FROM audit WHERE action LIKE 'Viewed ID%'")
def test_edits(client):
    login(client, "manager")
    post(client, "/customers/1/edit", name="New Name", phone="0501")
    post(client, "/vehicles/1/edit", branch="Deira", daily_rate=130)
    assert sql("SELECT name FROM customers")[0] == "New Name"
    assert sql("SELECT daily_rate FROM vehicles WHERE id=1")[0] == 130
def test_staff_cannot_edit_vehicle_or_export(client):
    login(client, "staff")
    assert post(client, "/vehicles/1/edit", branch="Deira", daily_rate=1).status_code == 403
    assert client.get("/reports/export.csv").status_code == 403
def test_csv(client):
    login(client, "manager"); assert b"Branch,Revenue AED" in client.get("/reports/export.csv").data
def test_lockout_is_per_address(client):
    for _ in range(5): post(client, "/login", username="manager", password="no")
    assert login(client, "manager").status_code == 429
    other = app.test_client(); other.environ_base["REMOTE_ADDR"] = "10.0.0.9"
    assert login(other, "manager").status_code == 200
def test_security_headers(client):
    headers = client.get("/login").headers
    assert "default-src" in headers["Content-Security-Policy"]
    assert headers["X-Frame-Options"] == "DENY"
def test_optional_filters(client):
    login(client, "manager"); book(client, 1, 1, 3)
    def found(query): return b"No bookings match" not in client.get("/?" + query).data
    assert found("q=&status=&branch=&from=&to=")
    assert found("q=D-1001") and found(f"from={date.today()}") and found(f"q=Test&to={date.today()+timedelta(5)}&status=booked")
    assert not found(f"from={date.today()+timedelta(30)}") and not found("q=zzz")
def test_damage_needs_notes_and_confirmation(client):
    login(client, "manager"); book(client, 1, 0, 2)
    data = dict(mileage=20100, fuel="1/2", condition="damaged")
    assert b"Describe the damage" in post(client, "/bookings/1/return", **data).data
    assert b"Check before completing" in post(client, "/bookings/1/return", notes="Scratched door", **data).data
    assert sql("SELECT status FROM bookings")[0] == "booked"
    page = post(client, "/bookings/1/return", notes="Scratched door", confirm=1, **data).data
    assert b"Scratched door" in page and b"1 damage report" in page
def test_photo_upload_rejects_non_images(client, tmp_path):
    app.config["CARS"] = str(tmp_path)
    login(client, "manager")
    send = lambda raw: post(client, "/vehicles/1/photo", photo=(io.BytesIO(raw), "car.png")).data
    assert b"Choose a JPG" in send(b"<script>")
    assert b"Photo saved" in send(b"\x89PNG\r\n\x1a\n0000")
def test_migration_keeps_data(client):
    with app.app_context():
        for q in ("DROP TABLE returns", "ALTER TABLE customers DROP COLUMN email", "ALTER TABLE customers DROP COLUMN notes", "ALTER TABLE vehicles DROP COLUMN image"):
            db().execute(q)
        db().commit(); migrate(); migrate()
    assert sql("SELECT name,email FROM customers")[0] == "Test Customer"
    assert sql("SELECT COUNT(*) FROM vehicles")[0] == 3
def test_dashboard_filters_and_drilldown(client):
    login(client, "manager"); book(client, 1, 0, 2)
    for q in ("", "?period=today", "?period=week", "?period=month", "?period=custom&from=bad&to=", "?state=Rented", "?cat=Economy&q=zzz"):
        assert client.get("/reports" + q).status_code == 200
    assert b"No records match" in client.get("/reports?period=custom&from=2000-01-01&to=2000-01-31").data
    assert b"Booking records (1)" in client.get("/reports?period=today&car=1").data
    assert b"Booking records (0)" in client.get("/reports?period=today&car=2").data
def test_excel_export_matches_data(client):
    login(client, "manager")
    sql("UPDATE customers SET name='=1+1'"); book(client, 1, 0, 2)
    wb = load_workbook(io.BytesIO(client.get("/reports/export.xlsx?period=today").data))
    cell = wb["Bookings"]["A2"]
    assert cell.value == "=1+1" and cell.data_type == "s"
    assert wb["Bookings"]["G2"].value == 240
def test_damaged_car_blocked_until_repaired(client):
    damage(client)
    assert b"waiting for damage repair" in book(client, 1, 3, 4).data
    login(client, "staff")
    assert post(client, "/vehicles/1/repaired", note="Fixed").status_code == 403
    login(client, "manager"); post(client, "/vehicles/1/repaired", note="Panel replaced")
    assert b"Booking saved" in book(client, 1, 3, 4).data
def test_upgrade_flags_previously_damaged_cars(client):
    damage(client)
    with app.app_context():
        db().execute("DROP TRIGGER damage_block"); db().execute("ALTER TABLE vehicles DROP COLUMN repair"); db().commit(); migrate()
    assert sql("SELECT repair FROM vehicles WHERE id=1")[0] == "Dent"
def test_user_management(client):
    login(client, "manager")
    post(client, "/users", username="newstaff", password="longpass123", role="staff", branch="Deira")
    other = app.test_client()
    post(other, "/login", username="newstaff", password="longpass123")
    assert other.get("/").status_code == 200
    uid = sql("SELECT id FROM users WHERE username='newstaff'")[0]
    post(client, f"/users/{uid}/deactivate")
    assert other.get("/").status_code == 302
    assert b"Wrong username" in post(other, "/login", username="newstaff", password="longpass123").data
    assert b"cannot deactivate your own" in post(client, "/users/1/deactivate").data
def test_staff_cannot_manage_users(client):
    login(client, "staff"); assert client.get("/users").status_code == 403

# --- New Distinction-level tests ---
def test_manager_can_update_encrypted_pii_and_audited(client):
    login(client, "manager")
    resp = post(client, "/customers/1/pii", id_no="784-1990-1234567-1", licence_no="DXB-998877")
    assert b"Updated ID of customer 1" in resp.data
    assert b"784-1990-1234567-1" in resp.data
    assert b"DXB-998877" in resp.data
    assert sql("SELECT 1 FROM audit WHERE action = 'Updated ID of customer 1'")
    with app.app_context():
        raw = db().execute("SELECT id_no FROM customers WHERE id=1").fetchone()[0]
        assert b"784-1990" not in raw

def test_staff_cannot_update_pii(client):
    login(client, "staff")
    assert post(client, "/customers/1/pii", id_no="X", licence_no="Y").status_code == 403

def test_vehicle_creation_rejects_invalid_inputs(client):
    login(client, "manager")
    resp = post(client, "/vehicles", plate="D-9999", model="Test", branch="Deira", daily_rate="-50", mileage="100", service_km="5000", service_date="2027-01-01")
    assert b"Enter valid vehicle details" in resp.data
    resp2 = post(client, "/vehicles", plate="D-9999", model="Test", branch="Deira", daily_rate="150", mileage="100", service_km="5000", service_date="not-a-date")
    assert b"Enter valid vehicle details" in resp2.data

def test_custom_error_pages(client):
    login(client, "staff")
    r403 = client.get("/reports")
    assert r403.status_code == 403 and b"Access Denied" in r403.data
    r404 = client.get("/customers/99999")
    assert r404.status_code == 404 and b"Not Found" in r404.data

def test_database_indexes_exist(client):
    with app.app_context():
        names = {r[0] for r in db().execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
    assert "idx_bookings_vehicle_status_dates" in names
    assert "idx_vehicles_branch" in names

def test_sample_seed_and_reporting(tmp_path):
    FAILS.clear()
    app.config["DB"] = str(tmp_path / "sample_fleet.db")
    with app.app_context():
        seed()
        assert db().execute("SELECT COUNT(*) FROM vehicles").fetchone()[0] == 60
    c = app.test_client()
    login(c, "manager")
    r = c.get("/reports")
    assert r.status_code == 200 and b"60" in r.data

def test_cannot_cancel_started_or_returned_booking(client):
    login(client, "manager")
    book(client, 1, 0, 2)  # starts today (already started)
    resp = post(client, "/bookings/1/cancel")
    assert b"Booking cancelled" not in resp.data
    assert b"not started yet" in resp.data
    assert sql("SELECT status FROM bookings WHERE id=1")[0] == "booked"

    # Return the booking, then attempt to cancel it
    post(client, "/bookings/1/return", mileage=20100, fuel="Full", condition="safe", confirm=1)
    resp2 = post(client, "/bookings/1/cancel")
    assert b"Booking cancelled" not in resp2.data
    assert sql("SELECT status FROM bookings WHERE id=1")[0] == "returned"
    assert not sql("SELECT 1 FROM audit WHERE action LIKE 'Cancelled booking 1%'")

def test_booking_shows_final_cost(client):
    login(client, "staff")
    page = client.get("/").data
    assert b"data-rate=" in page and b"booking-cost-preview" in page
    resp = book(client, 1, 1, 4)  # 3 days * AED 120 = AED 360.00
    assert b"Booking saved" in resp.data
    assert b"AED 360.00" in resp.data

def test_customer_registration_requires_driving_licence(client):
    login(client, "staff")
    r_missing = post(client, "/customers", name="Ali Hassan", phone="0501234567", id_no="784-1234", licence_no="")
    assert b"driving licence number" in r_missing.data
    assert sql("SELECT COUNT(*) FROM customers")[0] == 1

    r_short = post(client, "/customers", name="Ali Hassan", phone="0501234567", id_no="784-1234", licence_no="12")
    assert b"driving licence number" in r_short.data
    assert sql("SELECT COUNT(*) FROM customers")[0] == 1

    r_ok = post(client, "/customers", name="Ali Hassan", phone="0501234567", id_no="784-1234", licence_no="DXB-554433")
    assert b"Customer added" in r_ok.data
    assert sql("SELECT COUNT(*) FROM customers")[0] == 2
