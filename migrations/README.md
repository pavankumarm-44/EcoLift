# Database migration notes — v0.1.0

The v0.1 upgrade is additive and is executed by `database.init_db()` on application startup. It creates `customer_addresses`, `waste_categories`, and `schema_migrations`; adds `users.phone`; and adds nullable address/instruction snapshot fields to `bookings`. Existing users, bookings, booking events, and passwords are preserved.

Do not manually drop tables or reset the Neon database. Future releases will add explicit numbered migration files and a controlled migration runner.
