"""Management analytics dashboard and Excel/CSV export routes."""
import csv
import io

from flask import Blueprint, current_app, render_template, request
from openpyxl import Workbook

from db import query_all, record_audit
from reports import build
from security import login_required

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/reports")
@login_required("manager")
def dashboard():
    args = request.args.to_dict()
    keep = {k: args[k] for k in ("period", "from", "to") if k in args}
    audit_entries = query_all("SELECT * FROM audit ORDER BY id DESC LIMIT 20")
    return render_template("reports.html", keep=keep, args=args, audit=audit_entries, **build(query_all, args))


@reports_bp.get("/reports/export.xlsx")
@login_required("manager")
def export_excel():
    data = build(query_all, request.args.to_dict())
    workbook = Workbook()

    def write_sheet(worksheet, title, header, lines):
        worksheet.title = title
        worksheet.append(header)
        for line in lines:
            worksheet.append(line)
            for cell in worksheet[worksheet.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # Neutralize spreadsheet formula injection
        for col in "ABCDEFG":
            worksheet.column_dimensions[col].width = 18

    write_sheet(
        workbook.active,
        "Summary",
        ["Measure", "Value"],
        [["From", data["since"]], ["To", data["until"]]] + [list(item) for item in data["kpi"].items()],
    )
    write_sheet(
        workbook.create_sheet(),
        "Bookings",
        ["Customer", "Plate", "Model", "Start", "Finish", "Status", "AED"],
        [[r[k] for k in ("name", "plate", "model", "start", "finish", "status", "total")] for r in data["records"]],
    )
    write_sheet(
        workbook.create_sheet(),
        "Vehicles",
        ["Plate", "Model", "Category", "Status", "Rentals", "Booked %", "Revenue"],
        [[v[k] for k in ("plate", "model", "category", "state", "rentals", "use", "revenue")] for v in data["fleet"]],
    )

    buffer = io.BytesIO()
    workbook.save(buffer)
    record_audit("Exported Excel report")
    return current_app.response_class(
        buffer.getvalue(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=desert_wheels_report.xlsx"},
    )


@reports_bp.get("/reports/export.csv")
@login_required("manager")
def export_csv():
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Branch", "Revenue AED"])
    revenue_rows = query_all(
        "SELECT v.branch, SUM(b.total) FROM bookings b "
        "JOIN vehicles v ON v.id = b.vehicle_id "
        "WHERE b.status = 'returned' GROUP BY v.branch"
    )
    writer.writerows(tuple(row) for row in revenue_rows)
    return current_app.response_class(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=revenue.csv"},
    )
