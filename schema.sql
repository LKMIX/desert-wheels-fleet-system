-- Desert Wheels Fleet & Booking Management Schema (SQLite)
-- Foreign keys are enforced at connection time via PRAGMA foreign_keys = ON.

CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('staff', 'manager')),
    branch TEXT,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1))
);

CREATE TABLE audit (
    id INTEGER PRIMARY KEY,
    at TEXT DEFAULT CURRENT_TIMESTAMP,
    user TEXT,
    action TEXT NOT NULL
);

CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    id_no BLOB NOT NULL,
    licence_no BLOB NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE vehicles (
    id INTEGER PRIMARY KEY,
    plate TEXT UNIQUE NOT NULL,
    model TEXT NOT NULL,
    branch TEXT NOT NULL,
    daily_rate REAL NOT NULL CHECK(daily_rate > 0),
    mileage INTEGER NOT NULL CHECK(mileage >= 0),
    service_km INTEGER NOT NULL CHECK(service_km >= 0),
    service_date TEXT NOT NULL,
    image TEXT NOT NULL DEFAULT '',
    repair TEXT NOT NULL DEFAULT ''
);

CREATE TABLE bookings (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    vehicle_id INTEGER NOT NULL REFERENCES vehicles(id),
    start TEXT NOT NULL,
    finish TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'booked' CHECK(status IN ('booked', 'returned', 'cancelled')),
    total REAL NOT NULL CHECK(total >= 0),
    CHECK(finish > start)
);

CREATE TABLE returns (
    booking_id INTEGER PRIMARY KEY REFERENCES bookings(id),
    returned_on TEXT NOT NULL,
    mileage INTEGER NOT NULL CHECK(mileage >= 0),
    fuel TEXT NOT NULL CHECK(fuel IN ('Full', '3/4', '1/2', '1/4', 'Empty')),
    condition TEXT NOT NULL CHECK(condition IN ('safe', 'damaged')),
    notes TEXT NOT NULL,
    late_fee REAL NOT NULL CHECK(late_fee >= 0),
    staff TEXT NOT NULL
);

CREATE TABLE maintenance (
    id INTEGER PRIMARY KEY,
    vehicle_id INTEGER NOT NULL REFERENCES vehicles(id),
    done TEXT NOT NULL,
    note TEXT NOT NULL
);

-- Indexes to support fast filtering and reporting across a 180+ vehicle fleet
CREATE INDEX idx_bookings_vehicle_status_dates ON bookings(vehicle_id, status, start, finish);
CREATE INDEX idx_bookings_customer ON bookings(customer_id);
CREATE INDEX idx_vehicles_branch ON vehicles(branch);
CREATE INDEX idx_maintenance_vehicle ON maintenance(vehicle_id);
CREATE INDEX idx_audit_at ON audit(at DESC);

-- Business-rule triggers executed atomically inside INSERT
CREATE TRIGGER no_overlap BEFORE INSERT ON bookings
WHEN NEW.status = 'booked' AND EXISTS (
    SELECT 1 FROM bookings
    WHERE vehicle_id = NEW.vehicle_id
      AND status = 'booked'
      AND ((NEW.start < finish AND NEW.finish > start) OR finish < date('now', 'localtime'))
)
BEGIN
    SELECT RAISE(ABORT, 'Car already booked for those dates');
END;

CREATE TRIGGER service_block BEFORE INSERT ON bookings
WHEN NEW.status = 'booked' AND EXISTS (
    SELECT 1 FROM vehicles
    WHERE id = NEW.vehicle_id
      AND (mileage >= service_km OR NEW.finish >= service_date)
)
BEGIN
    SELECT RAISE(ABORT, 'Car is due for service');
END;

CREATE TRIGGER damage_block BEFORE INSERT ON bookings
WHEN NEW.status = 'booked' AND EXISTS (
    SELECT 1 FROM vehicles
    WHERE id = NEW.vehicle_id
      AND repair != ''
)
BEGIN
    SELECT RAISE(ABORT, 'Car is waiting for damage repair');
END;
