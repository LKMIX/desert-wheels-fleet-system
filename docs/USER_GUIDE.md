# Desert Wheels — User Guide

## 1. Logging In & Roles
Open `http://127.0.0.1:5000` and sign in with your assigned username and password. After 5 consecutive failed attempts from the same IP address for a given username, login is temporarily locked for 5 minutes.

* **Branch Staff** can manage bookings, returns, customers, and vehicle service records for their **assigned branch only**.
* **Managers** have full access across **all branches**, plus vehicle creation/editing, damage repair sign-off, encrypted customer ID/licence viewing and updating, staff account administration, and analytics/exports.

## 2. Managing Bookings (`/`)
1. **Create a booking:** Select a customer (any prior damage reports are flagged automatically), choose an available vehicle, enter valid future start and finish dates, and click **Book**.
   * The system automatically blocks overlapping bookings, overdue vehicles, cars due for service, and cars awaiting damage repair.
2. **Search & filter:** Filter by customer/plate/model, status (`booked`, `returned`, `cancelled`), branch (managers), or date range.
3. **Cancel a booking:** Click **Cancel** on any open booking whose pick-up date has not yet arrived. Once a rental has started, it can only be closed via **Return**.

## 3. Returning a Vehicle (`/bookings/<id>/return`)
1. Click **Return** on an active booking that has started.
2. **Step 1 (Inspect):** Enter the current odometer reading (must be >= recorded mileage), select the fuel level, choose **Returned safely** or **Damage found**, and enter damage notes if damaged.
3. **Step 2 (Review & confirm):** Verify the calculated late fee (1.5× daily rate per overdue day) and total amount, then click **Confirm return**.
   * If marked **Damaged**, the vehicle is automatically locked from future bookings until a manager records the repair.

## 4. Customers & Protected PII (`/customers`)
* **Add/Edit customer:** Enter full name, phone, email, Emirates ID/passport, and driving licence number. ID and licence numbers are encrypted immediately on save.
* **Rental history:** Click **History** to view all past bookings, return inspections, and damage counts.
* **View/Update ID & Licence (Managers only):** Click **View or update ID and licence** on a customer profile. Every view and update is recorded in the audit log.

## 5. Fleet & Maintenance (`/vehicles`)
* **Record service:** Expand **Manage** on any vehicle, enter a service note, and click **Record service**. This logs the service and advances the next service threshold by +10,000 km and +180 days.
* **Mark repaired (Managers only):** On any vehicle flagged **Under repair**, enter the repair summary and click **Mark repaired** to return it to service.
* **Add/Edit/Upload photo (Managers only):** Add new vehicles, update daily rates or branch assignments, or upload JPG/PNG/WEBP photos (max 3 MB).

## 6. Management Reports & Exports (`/reports` — Managers Only)
* Filter by **Today**, **This week**, **This month**, **This year**, or a **Custom** date range.
* Click any chart point, bar, or donut segment to drill down into matching booking records or vehicles.
* Export filtered data to **Excel (`.xlsx`)**, print to **PDF**, or download all-time branch revenue as **CSV**.

## 7. User Administration (`/users` — Managers Only)
* Create new staff or manager accounts (minimum 8-character password), reset passwords, or deactivate/restore accounts. Managers cannot deactivate their own account.
