"""Booking creation, filtering, cancellation, and two-step vehicle return workflow."""
from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from db import get_branches, get_db, query_all, record_audit, save_write
from security import can_access_vehicle, guard_booking, login_required

bookings_bp = Blueprint("bookings", __name__)


@bookings_bp.route("/", methods=["GET", "POST"])
@login_required()
def index():
    if request.method == "POST":
        form = request.form
        try:
            start = date.fromisoformat(form["start"])
            finish = date.fromisoformat(form["finish"])
            vehicle_id = int(form["vehicle"])
            customer_id = int(form["customer"])
            vehicle = get_db().execute("SELECT daily_rate FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
            if start < date.today() or finish <= start or not vehicle or not can_access_vehicle(vehicle_id):
                raise ValueError
            total = (finish - start).days * vehicle["daily_rate"]
            save_write(
                "INSERT INTO bookings(customer_id, vehicle_id, start, finish, total) VALUES(?, ?, ?, ?, ?)",
                (customer_id, vehicle_id, str(start), str(finish), total),
                f"Booking saved — Final cost: AED {total:.2f}",
                immediate=True,
            )
        except (KeyError, ValueError):
            flash("Choose a car and valid future dates")
        return redirect(url_for("bookings.index"))

    branch_scope = session.get("branch")
    filters = {k: request.args.get(k, "").strip() for k in ("q", "status", "branch", "from", "to")}
    where_clauses, params = ["1=1"], []

    def add_filter(clause: str, *values):
        where_clauses.append(clause)
        params.extend(values)

    if filters["q"]:
        term = f"%{filters['q']}%"
        add_filter(
            "(c.name LIKE ? OR c.phone LIKE ? OR c.email LIKE ? OR v.plate LIKE ? OR v.model LIKE ?)",
            term, term, term, term, term,
        )
    if filters["status"]:
        add_filter("b.status = ?", filters["status"])
    if branch_scope or filters["branch"]:
        add_filter("v.branch = ?", branch_scope or filters["branch"])
    if filters["from"]:
        add_filter("b.finish >= ?", filters["from"])
    if filters["to"]:
        add_filter("b.start <= ?", filters["to"])

    items = query_all(
        "SELECT b.*, c.name, v.plate, v.model, v.image "
        "FROM bookings b "
        "JOIN customers c ON c.id = b.customer_id "
        "JOIN vehicles v ON v.id = b.vehicle_id "
        "WHERE " + " AND ".join(where_clauses) + " ORDER BY b.start DESC",
        *params,
    )
    customers = query_all(
        "SELECT c.id, c.name, COUNT(r.booking_id) AS n "
        "FROM customers c "
        "LEFT JOIN bookings b ON b.customer_id = c.id "
        "LEFT JOIN returns r ON r.booking_id = b.id AND r.condition = 'damaged' "
        "GROUP BY c.id ORDER BY c.name"
    )
    cars = query_all(
        "SELECT * FROM vehicles WHERE repair = '' AND (? IS NULL OR branch = ?) ORDER BY plate",
        branch_scope,
        branch_scope,
    )
    return render_template(
        "bookings.html",
        today=str(date.today()),
        items=items,
        f=filters,
        branches=get_branches(),
        customers=customers,
        cars=cars,
    )


@bookings_bp.post("/bookings/<int:booking_id>/cancel")
@login_required()
def cancel(booking_id: int):
    guard_booking(booking_id)
    conn = get_db()
    with conn:
        updated = conn.execute(
            "UPDATE bookings SET status = 'cancelled' WHERE id = ? AND status = 'booked' AND start > ?",
            (booking_id, str(date.today())),
        ).rowcount
    if updated:
        record_audit(f"Cancelled booking {booking_id}")
        flash("Booking cancelled")
    else:
        flash("Only an open booking that has not started yet can be cancelled")
    return redirect(url_for("bookings.index"))


@bookings_bp.route("/bookings/<int:booking_id>/return", methods=["GET", "POST"])
@login_required()
def return_vehicle(booking_id: int):
    guard_booking(booking_id)
    booking = get_db().execute(
        "SELECT b.*, c.name, c.phone, c.id AS cid, v.plate, v.model, v.image, v.mileage, v.daily_rate, v.branch "
        "FROM bookings b "
        "JOIN customers c ON c.id = b.customer_id "
        "JOIN vehicles v ON v.id = b.vehicle_id "
        "WHERE b.id = ?",
        (booking_id,),
    ).fetchone()

    if booking["status"] != "booked" or booking["start"] > str(date.today()):
        flash("Only a rental that has started and is still open can be returned")
        return redirect(url_for("bookings.index"))

    late_days = max(0, (date.today() - date.fromisoformat(booking["finish"])).days)
    late_fee = late_days * booking["daily_rate"] * 1.5
    form = request.form
    review = False

    if request.method == "POST" and not form.get("edit"):
        mileage = form.get("mileage", type=int)
        fuel = form.get("fuel", "")
        condition = form.get("condition", "")
        notes = form.get("notes", "").strip()

        if mileage is None or mileage < booking["mileage"]:
            flash("Mileage cannot be lower than the current reading")
        elif fuel not in ("Full", "3/4", "1/2", "1/4", "Empty") or condition not in ("safe", "damaged"):
            flash("Choose the fuel level and condition")
        elif condition == "damaged" and not notes:
            flash("Describe the damage")
        elif not form.get("confirm"):
            review = True
        else:
            conn = get_db()
            with conn:
                updated = conn.execute(
                    "UPDATE bookings SET status = 'returned', total = total + ? WHERE id = ? AND status = 'booked'",
                    (late_fee, booking_id),
                ).rowcount
                if updated:
                    conn.execute(
                        "INSERT INTO returns VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                        (booking_id, str(date.today()), mileage, fuel, condition, notes, late_fee, session["user"]),
                    )
                    conn.execute("UPDATE vehicles SET mileage = ? WHERE id = ?", (mileage, booking["vehicle_id"]))
                    if condition == "damaged":
                        conn.execute("UPDATE vehicles SET repair = ? WHERE id = ?", (notes, booking["vehicle_id"]))
            record_audit(f"Returned booking {booking_id} ({condition})")
            flash(f"Vehicle returned. Late fee: AED {late_fee:.2f}")
            upcoming = conn.execute(
                "SELECT COUNT(*) FROM bookings WHERE vehicle_id = ? AND status = 'booked'",
                (booking["vehicle_id"],),
            ).fetchone()[0]
            if condition == "damaged" and upcoming:
                flash(f"Warning: {upcoming} existing booking(s) use this car. Contact those customers.")
            return redirect(url_for("customers.detail", customer_id=booking["cid"]))

    return render_template("return.html", b=booking, days=late_days, fee=late_fee, form=form, review=review)
