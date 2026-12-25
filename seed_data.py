"""Rebuild fleet.db with fictitious sample data (60 vehicles and 80 customers across 3 branches)."""
import os
import random
from datetime import date, timedelta

from app import app, cipher, db, init_db

FIRST = "Amina Omar Layla Yousef Sara Khalid Noor Hassan Maya Tariq Priya Daniel".split()
LAST = "Haddad Nasser Farouk Saleh Mansour Khoury Nair Smith Rahman Aziz".split()
MODELS = [
    ("Toyota Yaris", 120), ("Nissan Sunny", 110), ("Toyota Corolla", 150), ("Hyundai Elantra", 145),
    ("Kia Sportage", 220), ("Hyundai Tucson", 210), ("Mitsubishi Pajero", 320), ("Nissan Patrol", 450),
    ("BMW 5 Series", 550), ("Toyota Hiace", 300),
]
BRANCHES = ["Dubai Marina", "Deira", "Sharjah"]


def day(offset: int) -> str:
    return str(date.today() + timedelta(days=offset))


def seed(cars: int = 60, people: int = 80) -> None:
    random.seed(22)
    init_db()
    conn = db()
    for i in range(2, people + 1):
        conn.execute(
            "INSERT INTO customers(name, phone, id_no, licence_no) VALUES(?, ?, ?, ?)",
            (
                f"{random.choice(FIRST)} {random.choice(LAST)}",
                f"050000{i:04d}",
                cipher.encrypt(f"TEST-ID-{i}".encode()),
                cipher.encrypt(f"TEST-LIC-{i}".encode()),
            ),
        )
    for i in range(4, cars + 1):
        model, rate = random.choice(MODELS)
        km = random.randrange(5000, 90000, 100)
        conn.execute(
            "INSERT INTO vehicles(plate, model, branch, daily_rate, mileage, service_km, service_date) VALUES(?, ?, ?, ?, ?, ?, ?)",
            (f"DW-{1000+i}", model, BRANCHES[i % 3], rate, km, km + random.randrange(1000, 10000, 500), day(random.randint(60, 300))),
        )

    def book(car: int, start_offset: int, end_offset: int, status: str) -> None:
        rate = conn.execute("SELECT daily_rate FROM vehicles WHERE id = ?", (car,)).fetchone()[0]
        conn.execute(
            "INSERT INTO bookings(customer_id, vehicle_id, start, finish, status, total) VALUES(?, ?, ?, ?, ?, ?)",
            (random.randint(1, people), car, day(start_offset), day(end_offset), status, (end_offset - start_offset) * rate),
        )

    for car in range(4, cars + 1):
        for start_offset in (-28, -20, -12):
            book(car, start_offset, start_offset + random.randint(2, 6), "cancelled" if random.random() < 0.1 else "returned")
        kind = car % 6
        if kind == 0:
            book(car, -5, -1, "booked")
        elif kind in (1, 2):
            book(car, -1, random.randint(2, 6), "booked")
        elif kind == 3:
            book(car, random.randint(3, 10), 14, "booked")
        if car % 7 == 0:
            conn.execute(
                "INSERT INTO maintenance(vehicle_id, done, note) VALUES(?, ?, ?)",
                (car, day(-random.randint(8, 90)), random.choice(["Oil and filter change", "Tyre rotation", "Brake inspection"])),
            )
    conn.commit()


if __name__ == "__main__":
    path = app.config["DB"]
    if os.path.exists(path):
        os.replace(path, path + ".bak")
    with app.app_context():
        seed()
        for table in ("vehicles", "customers", "bookings", "maintenance"):
            print(table, db().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
