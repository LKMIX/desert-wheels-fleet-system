# Desert Wheels Fleet and Booking Management System

A multi-branch car rental management web application built with **Python (Flask)** and **SQLite** for Desert Wheels Car Rental (Dubai Marina, Deira, and Sharjah branches).

## Quick Start

```bash
pip install -r requirements.txt
python seed_data.py   # Optional: populate 60 fictitious vehicles and 80 customers
python app.py         # Open http://127.0.0.1:5000
python -m pytest -v   # Run the automated test suite
```

### Demo Credentials (Fictitious — Change for Production)
| Username | Password | Role | Branch Scope |
| :--- | :--- | :--- | :--- |
| `manager` | `manager123` | Manager | All branches |
| `staff` | `staff123` | Branch Staff | Dubai Marina |
| `sharjah_staff` | `sharjah123` | Branch Staff | Sharjah |

## Support Documentation
* **User Guide:** `docs/USER_GUIDE.md` — Role-based instructions for Branch Staff and Managers.
* **Technical Documentation:** `docs/TECHNICAL_DOCS.md` — Modular architecture, database schema and triggers, security controls, and change log.

## Libraries Used
Built with Flask, Werkzeug, cryptography (Fernet), openpyxl, and pytest.
