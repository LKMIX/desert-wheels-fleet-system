"""Analytics and KPI calculations for the Desert Wheels management dashboard."""
from collections import Counter
from datetime import date, timedelta

VEHICLE_CATEGORIES = {
    "Toyota Yaris": "Economy",
    "Nissan Sunny": "Economy",
    "Toyota Corolla": "Sedan",
    "Hyundai Elantra": "Sedan",
    "Kia Sportage": "SUV",
    "Hyundai Tucson": "SUV",
    "Mitsubishi Pajero": "SUV",
    "Nissan Patrol": "SUV",
    "BMW 5 Series": "Luxury",
    "Toyota Hiace": "Van",
}


def resolve_period(args: dict) -> tuple[str, date, date]:
    """Resolve the requested reporting window (today, week, month, year, or custom)."""
    today = date.today()
    name = args.get("period", "year")
    if name == "today":
        return name, today, today
    if name == "week":
        start = today - timedelta(days=today.weekday())
        return name, start, start + timedelta(days=6)
    if name == "month":
        start = today.replace(day=1)
        next_month = (start + timedelta(days=32)).replace(day=1)
        return name, start, next_month - timedelta(days=1)
    if name == "custom":
        try:
            start = date.fromisoformat(args["from"])
            end = date.fromisoformat(args["to"])
            if start <= end:
                return name, start, end
        except (KeyError, ValueError):
            pass
    return "year", date(today.year, 1, 1), date(today.year, 12, 31)


def build(query_rows, args: dict) -> dict:
    """Build all dashboard KPIs, SVG chart series, fleet utilisation, and filtered records."""
    period_name, start_date, end_date = resolve_period(args)
    today = date.today()
    today_iso = str(today)
    since, until = str(start_date), str(end_date)

    all_bookings = [
        dict(row)
        for row in query_rows(
            "SELECT b.*, c.name, v.plate, v.model, v.branch, COALESCE(r.returned_on, b.finish) AS done_on "
            "FROM bookings b "
            "JOIN customers c ON c.id = b.customer_id "
            "JOIN vehicles v ON v.id = b.vehicle_id "
            "LEFT JOIN returns r ON r.booking_id = b.id "
            "ORDER BY b.start DESC"
        )
    ]

    started = [b for b in all_bookings if since <= b["start"] <= until]
    active_in_period = [b for b in started if b["status"] != "cancelled"]
    completed = [b for b in all_bookings if b["status"] == "returned" and since <= b["done_on"] <= until]

    # Bucket by day for windows <= 62 days, otherwise by YYYY-MM
    bucket_len = 10 if (end_date - start_date).days <= 62 else 7
    keys = sorted({
        str(start_date + timedelta(days=n))[:bucket_len]
        for n in range(min((end_date - start_date).days + 1, 3700))
    })

    revenue_by_bucket = Counter()
    for booking in completed:
        revenue_by_bucket[booking["done_on"][:bucket_len]] += booking["total"]
    bookings_by_bucket = Counter(b["start"][:bucket_len] for b in active_in_period)

    rented_ids = {b["vehicle_id"] for b in all_bookings if b["status"] == "booked" and b["start"] <= today_iso}
    fleet = [dict(v) for v in query_rows("SELECT * FROM vehicles ORDER BY plate")]
    utilisation_end = min(end_date, today)
    period_days = max((utilisation_end - start_date).days + 1, 1)

    for vehicle in fleet:
        if vehicle["repair"]:
            vehicle["state"] = "Under repair"
        elif vehicle["id"] in rented_ids:
            vehicle["state"] = "Rented"
        elif vehicle["mileage"] >= vehicle["service_km"] or vehicle["service_date"] <= today_iso:
            vehicle["state"] = "Service due"
        else:
            vehicle["state"] = "Available"

        vehicle["category"] = VEHICLE_CATEGORIES.get(vehicle["model"], "Other")
        vehicle_bookings = [b for b in all_bookings if b["vehicle_id"] == vehicle["id"] and b["status"] != "cancelled"]
        vehicle["rentals"] = sum(since <= b["start"] <= until for b in vehicle_bookings)
        vehicle["revenue"] = sum(b["total"] for b in completed if b["vehicle_id"] == vehicle["id"])

        used_days = sum(
            max(0, (min(date.fromisoformat(b["finish"]), utilisation_end) - max(date.fromisoformat(b["start"]), start_date)).days)
            for b in vehicle_bookings
        )
        vehicle["use"] = min(100, round(100 * used_days / period_days, 1))

    branch_revenue = Counter()
    for booking in completed:
        branch_revenue[booking["branch"]] += booking["total"]

    category_rentals = Counter()
    for vehicle in fleet:
        category_rentals[vehicle["category"]] += vehicle["rentals"]

    def top_entities(key: str):
        counts = Counter(
            (b[key], b["name"] if key == "customer_id" else f'{b["model"]} {b["plate"]}')
            for b in active_in_period
        )
        return counts.most_common(8)

    records = started
    if args.get("done"):
        records = [b for b in completed if b["done_on"].startswith(args["done"])]
    if args.get("month"):
        records = [b for b in records if b["start"].startswith(args["month"])]
    for param, field in (("car", "vehicle_id"), ("cust", "customer_id")):
        if args.get(param):
            records = [b for b in records if str(b[field]) == args[param]]
    if args.get("cat"):
        records = [b for b in records if VEHICLE_CATEGORIES.get(b["model"], "Other") == args["cat"]]
    if args.get("status"):
        records = [b for b in records if b["status"] == args["status"]]

    search_term = args.get("q", "").strip().lower()
    if search_term:
        records = [
            b for b in records
            if search_term in f'{b["name"]} {b["plate"]} {b["model"]} {b["branch"]}'.lower()
        ]

    state_filter = args.get("state")
    state_counts = Counter(v["state"] for v in fleet)

    donut = []
    offset = 25
    palette = (
        ("Available", "#387A5A"),
        ("Rented", "#6D1F3C"),
        ("Service due", "#B99A62"),
        ("Under repair", "#B83A46"),
    )
    for label, colour in palette:
        pct = 100 * state_counts[label] / max(len(fleet), 1)
        donut.append((label, state_counts[label], pct, offset, colour))
        offset -= pct

    peak_revenue = max([revenue_by_bucket[k] for k in keys] + [1])
    points = [
        (
            k,
            revenue_by_bucket[k],
            round(20 + i * 560 / max(len(keys) - 1, 1), 1),
            round(170 - 150 * revenue_by_bucket[k] / peak_revenue, 1),
        )
        for i, k in enumerate(keys)
    ]

    return {
        "period": period_name,
        "since": since,
        "until": until,
        "points": points,
        "peak": peak_revenue,
        "months": [(k, bookings_by_bucket[k]) for k in keys],
        "donut": donut,
        "cars": top_entities("vehicle_id"),
        "customers": top_entities("customer_id"),
        "cats": category_rentals.most_common(),
        "branches": branch_revenue.most_common(),
        "records": records,
        "fleet": [v for v in fleet if not state_filter or v["state"] == state_filter],
        "late": [b for b in all_bookings if b["status"] == "booked" and b["finish"] < today_iso],
        "kpi": {
            "Cars": len(fleet),
            "Available now": state_counts["Available"],
            "Rented now": state_counts["Rented"],
            "Service due now": state_counts["Service due"],
            "Under repair": state_counts["Under repair"],
            "Bookings": len(started),
            "Active rentals": len(rented_ids),
            "Completed": len(completed),
            "Revenue (AED)": f'{sum(b["total"] for b in completed):,.0f}',
        },
    }
