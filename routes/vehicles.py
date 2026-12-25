"""Fleet management, maintenance/service logging, damage repair sign-off, and photo uploads."""
import os
from datetime import date, timedelta

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for

from db import get_branches, get_db, query_all, record_audit, save_write
from security import can_access_vehicle, login_required

vehicles_bp = Blueprint("vehicles", __name__)


@vehicles_bp.route("/vehicles", methods=["GET", "POST"])
@login_required()
def index():
    if request.method == "POST":
        if session["role"] != "manager":
            abort(403)
        form = request.form
        try:
            plate = form.get("plate", "").strip()
            model = form.get("model", "").strip()
            branch = form.get("branch", "").strip()
            daily_rate = float(form.get("daily_rate", ""))
            mileage = int(form.get("mileage", ""))
            service_km = int(form.get("service_km", ""))
            service_date = date.fromisoformat(form.get("service_date", ""))
            if not (plate and model and branch) or daily_rate <= 0 or mileage < 0 or service_km < 0:
                raise ValueError
            save_write(
                "INSERT INTO vehicles(plate, model, branch, daily_rate, mileage, service_km, service_date) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (plate, model, branch, daily_rate, mileage, service_km, str(service_date)),
                "Vehicle added",
            )
        except ValueError:
            flash("Enter valid vehicle details (positive rate, non-negative mileage, valid service date)")
        return redirect(url_for("vehicles.index"))

    branch_scope = session.get("branch")
    branch_filter = request.args.get("branch", "").strip()
    search = f"%{request.args.get('q', '').strip()}%"
    items = query_all(
        "SELECT * FROM vehicles "
        "WHERE (? IS NULL OR branch = ?) "
        "AND (? = '' OR branch = ?) "
        "AND (plate LIKE ? OR model LIKE ?) "
        "ORDER BY plate",
        branch_scope,
        branch_scope,
        branch_filter,
        branch_filter,
        search,
        search,
    )
    log = query_all(
        "SELECT m.*, v.plate FROM maintenance m JOIN vehicles v ON v.id = m.vehicle_id ORDER BY m.done DESC, m.id DESC"
    )
    today_iso = str(date.today())
    status_filter = request.args.get("status", "").strip()
    if status_filter == "repair":
        items = [v for v in items if v["repair"]]
    elif status_filter == "service":
        items = [v for v in items if not v["repair"] and (v["mileage"] >= v["service_km"] or v["service_date"] <= today_iso)]
    elif status_filter == "ready":
        items = [v for v in items if not v["repair"] and v["mileage"] < v["service_km"] and v["service_date"] > today_iso]
    return render_template("vehicles.html", branches=get_branches(), items=items, log=log, today=today_iso, status_filter=status_filter)


@vehicles_bp.post("/vehicles/<int:vehicle_id>/service")
@login_required()
def record_service(vehicle_id: int):
    if not can_access_vehicle(vehicle_id):
        abort(403)
    note = request.form.get("note", "").strip()
    car = get_db().execute("SELECT mileage FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    if note and car:
        conn = get_db()
        with conn:
            conn.execute("INSERT INTO maintenance(vehicle_id, done, note) VALUES(?, ?, ?)", (vehicle_id, str(date.today()), note))
            conn.execute(
                "UPDATE vehicles SET service_km = ?, service_date = ? WHERE id = ?",
                (car["mileage"] + 10000, str(date.today() + timedelta(days=180)), vehicle_id),
            )
        record_audit(f"Serviced vehicle {vehicle_id}")
        flash("Service recorded")
    else:
        flash("Enter a service note")
    return redirect(url_for("vehicles.index"))


@vehicles_bp.post("/vehicles/<int:vehicle_id>/edit")
@login_required("manager")
def edit(vehicle_id: int):
    rate = request.form.get("daily_rate", type=float)
    branch = request.form.get("branch", "").strip()
    if rate and rate > 0 and branch:
        save_write(
            "UPDATE vehicles SET daily_rate = ?, branch = ? WHERE id = ?",
            (rate, branch, vehicle_id),
            f"Vehicle {vehicle_id} updated",
        )
    else:
        flash("Enter a branch and a positive rate")
    return redirect(url_for("vehicles.index"))


@vehicles_bp.post("/vehicles/<int:vehicle_id>/repaired")
@login_required("manager")
def mark_repaired(vehicle_id: int):
    note = request.form.get("note", "").strip()
    car = get_db().execute("SELECT repair FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    if not note or not car or not car["repair"]:
        flash("Describe the repair for a car that is waiting for one")
    else:
        conn = get_db()
        with conn:
            conn.execute(
                "INSERT INTO maintenance(vehicle_id, done, note) VALUES(?, ?, ?)",
                (vehicle_id, str(date.today()), f"Repair: {note} (damage: {car['repair']})"),
            )
            conn.execute("UPDATE vehicles SET repair = '' WHERE id = ?", (vehicle_id,))
        record_audit(f"Repaired vehicle {vehicle_id}")
        flash("Repair recorded. The car can be booked again.")
    return redirect(url_for("vehicles.index"))


@vehicles_bp.post("/vehicles/<int:vehicle_id>/photo")
@login_required("manager")
def upload_photo(vehicle_id: int):
    uploaded = request.files.get("photo")
    header = uploaded.stream.read(12) if uploaded else b""
    ext = (
        "jpg" if header[:3] == b"\xff\xd8\xff"
        else "png" if header[:8] == b"\x89PNG\r\n\x1a\n"
        else "webp" if header[8:] == b"WEBP"
        else None
    )
    if not ext or not get_db().execute("SELECT 1 FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone():
        flash("Choose a JPG, PNG or WEBP image under 3 MB")
    else:
        os.makedirs(current_app.config["CARS"], exist_ok=True)
        uploaded.stream.seek(0)
        filename = f"{vehicle_id}.{ext}"
        uploaded.save(os.path.join(current_app.config["CARS"], filename))
        save_write("UPDATE vehicles SET image = ? WHERE id = ?", (filename, vehicle_id), "Photo saved")
    return redirect(url_for("vehicles.index"))
