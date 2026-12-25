"""Customer management, rental history, and encrypted PII access/update routes."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from db import get_db, query_all, record_audit, save_write
from security import decrypt_pii, encrypt_pii, login_required

customers_bp = Blueprint("customers", __name__)


@customers_bp.route("/customers", methods=["GET", "POST"])
@login_required()
def index():
    if request.method == "POST":
        values = [request.form.get(k, "").strip() for k in ("name", "phone", "id_no", "licence_no", "email", "notes")]
        name, phone, id_no, licence_no, email, notes = values
        if not licence_no or len(licence_no) < 4:
            flash("A valid driving licence number (at least 4 characters) is required to register a customer")
        elif not (name and phone and id_no):
            flash("Full name, phone number, Emirates ID / passport, and driving licence are required")
        else:
            save_write(
                "INSERT INTO customers(name, phone, id_no, licence_no, email, notes) VALUES(?, ?, ?, ?, ?, ?)",
                (name, phone, encrypt_pii(id_no), encrypt_pii(licence_no), email, notes),
                "Customer added",
            )
        return redirect(url_for("customers.index"))

    search = f"%{request.args.get('q', '').strip()}%"
    items = query_all(
        "SELECT c.id, c.name, c.phone, c.email, COUNT(b.id) AS rentals, "
        "COUNT(CASE WHEN r.condition = 'damaged' THEN 1 END) AS damage "
        "FROM customers c "
        "LEFT JOIN bookings b ON b.customer_id = c.id "
        "LEFT JOIN returns r ON r.booking_id = b.id "
        "WHERE c.name LIKE ? OR c.phone LIKE ? OR c.email LIKE ? "
        "GROUP BY c.id ORDER BY c.name",
        search,
        search,
        search,
    )
    return render_template("customers.html", items=items)


@customers_bp.route("/customers/<int:customer_id>")
@login_required()
def detail(customer_id: int):
    customer = get_db().execute(
        "SELECT id, name, phone, email, notes FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if not customer:
        abort(404)

    history = query_all(
        "SELECT b.*, v.plate, v.model, v.image, r.returned_on, r.condition, r.notes AS damage, "
        "r.fuel, r.mileage AS km, r.late_fee, r.staff "
        "FROM bookings b "
        "JOIN vehicles v ON v.id = b.vehicle_id "
        "LEFT JOIN returns r ON r.booking_id = b.id "
        "WHERE b.customer_id = ? ORDER BY b.start DESC",
        customer_id,
    )
    damage_count = sum(h["condition"] == "damaged" for h in history)
    return render_template("customer.html", c=customer, history=history, damage=damage_count)


@customers_bp.post("/customers/<int:customer_id>/edit")
@login_required()
def edit(customer_id: int):
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    notes = request.form.get("notes", "").strip()
    if name and phone:
        save_write(
            "UPDATE customers SET name = ?, phone = ?, email = ?, notes = ? WHERE id = ?",
            (name, phone, email, notes, customer_id),
            f"Customer {customer_id} updated",
        )
    else:
        flash("Name and phone are required")
    return redirect(url_for("customers.detail", customer_id=customer_id))


@customers_bp.route("/customers/<int:customer_id>/pii", methods=["GET", "POST"])
@login_required("manager")
def pii(customer_id: int):
    customer = get_db().execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    if not customer:
        abort(404)

    if request.method == "POST":
        new_id = request.form.get("id_no", "").strip()
        new_licence = request.form.get("licence_no", "").strip()
        if not new_id or not new_licence:
            flash("Emirates ID / passport and licence number are required")
        else:
            save_write(
                "UPDATE customers SET id_no = ?, licence_no = ? WHERE id = ?",
                (encrypt_pii(new_id), encrypt_pii(new_licence), customer_id),
                f"Updated ID of customer {customer_id}",
            )
        return redirect(url_for("customers.pii", customer_id=customer_id))

    record_audit(f"Viewed ID of customer {customer_id}")
    return render_template(
        "pii.html",
        customer_id=customer_id,
        name=customer["name"],
        id_no=decrypt_pii(customer["id_no"]),
        licence=decrypt_pii(customer["licence_no"]),
    )
