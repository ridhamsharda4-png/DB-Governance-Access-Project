# ACCESSGUARD — DB Access Governance Prototype

A Flask + SQLite interactive prototype for the Database Access Governance assignment.

## Features
- Access inventory explorer (user-first and database/object-first via filtering)
- Access requests persisted in SQLite
- Approve/reject flow; approvals create time-limited access grants
- Grant revocation and audit logging
- Prototype risk signals (inactive identity, elevated permissions, expiry)
- Audit trail view and CSV export
- Responsive dark UI dashboard

## Run
1. Python 3.9+ recommended
2. `pip install -r requirements.txt`
3. `python app.py`
4. Open `http://127.0.0.1:5000`

Database `accessguard.db` is created on first run and seeded with demonstration data.

**Important:** This is a local educational prototype with sample records. It does not connect to or modify real database-engine permissions, authenticate users, or provide production-grade security. Expiry is surfaced as a signal; the demo does not automatically revoke permissions in external systems.
