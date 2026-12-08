import os
import re
import secrets
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps

import psycopg
from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db, init_db, bootstrap_admin

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-secret"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "true").lower() == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)
SLOTS = ("08:00–10:00", "10:00–12:00", "12:00–14:00", "14:00–16:00", "16:00–18:00")
CAPACITY = max(1, int(os.environ.get("BOOKING_CAPACITY_PER_SLOT", "12")))
SERVICE_PINCODES = {p.strip() for p in os.environ.get("SERVICE_PINCODES", "560001,560002,560003,560004,560005,560006,560008,560009,560010,560011,560017,560018,560025,560027,560034,560038,560041,560043,560066,560068,560076,560078,560085,560095,560102,560103").split(",") if p.strip()}


def money_inr(value):
    return "₹" + f"{Decimal(value):,.2f}"

app.jinja_env.filters["inr"] = money_inr


@app.before_request
def load_user_and_csrf():
    g.user = None
    if session.get("user_id"):
        with get_db() as conn:
            g.user = conn.execute(
                "SELECT id,name,email,phone,role FROM users WHERE id=%s AND is_active=true",
                (session["user_id"],),
            ).fetchone()
        if g.user is None:
            session.clear()
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)


@app.before_request
def csrf_protect():
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        expected = session.get("csrf_token")
        if not sent or not expected or not secrets.compare_digest(sent, expected):
            abort(400, description="Security token expired. Refresh the page and try again.")


@app.context_processor
def inject_globals():
    return {"csrf_token": session.get("csrf_token", ""), "current_user": getattr(g, "user", None)}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            flash("Please sign in to continue.", "info")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def get_customer_addresses(customer_id, active_only=True):
    query = "SELECT * FROM customer_addresses WHERE customer_id=%s"
    if active_only:
        query += " AND is_active=true"
    query += " ORDER BY is_default DESC, created_at DESC"
    with get_db() as conn:
        return conn.execute(query, (customer_id,)).fetchall()


@app.get("/")
def index():
    with get_db() as conn:
        categories = conn.execute("SELECT * FROM waste_categories WHERE is_active=true ORDER BY sort_order").fetchall()
    return render_template("index.html", waste_types=categories)


@app.get("/health")
def health():
    return jsonify(status="ok", service=os.environ.get("SERVICE_NAME", "EcoLift"), version="0.1.0")


@app.get("/health/db")
def health_db():
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()
        return jsonify(status="ok", database="connected")
    except Exception:
        app.logger.exception("Database health check failed")
        return jsonify(status="error", database="unavailable"), 503


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(name) < 2 or len(name) > 100 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(password) < 10:
            flash("Enter a valid name and email. Password must be at least 10 characters.", "error")
            return render_template("auth.html", mode="register")
        try:
            with get_db() as conn:
                user = conn.execute(
                    "INSERT INTO users(name,email,password_hash,role) VALUES(%s,%s,%s,'customer') RETURNING id",
                    (name, email, generate_password_hash(password)),
                ).fetchone()
            session.clear()
            session["user_id"] = user["id"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            session.permanent = True
            return redirect(url_for("dashboard"))
        except psycopg.errors.UniqueViolation:
            flash("An account with that email already exists.", "error")
        except Exception:
            app.logger.exception("Registration failed")
            flash("We couldn't create your account. Please try again.", "error")
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with get_db() as conn:
            user = conn.execute("SELECT id,name,email,password_hash,role,is_active FROM users WHERE email=%s", (email,)).fetchone()
        if user and user["is_active"] and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            session.permanent = True
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("auth.html", mode="login")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("index"))


@app.get("/dashboard")
@login_required
def dashboard():
    if g.user["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    if g.user["role"] == "worker":
        return redirect(url_for("worker_dashboard"))
    with get_db() as conn:
        bookings = conn.execute("SELECT * FROM bookings WHERE customer_id=%s ORDER BY created_at DESC LIMIT 20", (g.user["id"],)).fetchall()
        address_count = conn.execute("SELECT COUNT(*) AS n FROM customer_addresses WHERE customer_id=%s AND is_active=true", (g.user["id"],)).fetchone()["n"]
    return render_template("customer_dashboard.html", bookings=bookings, address_count=address_count)


@app.route("/account/profile", methods=["GET", "POST"])
@roles_required("customer")
def customer_profile():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        if len(name) < 2 or len(name) > 100 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid name and email address.", "error")
            return redirect(url_for("customer_profile"))
        if phone and not re.fullmatch(r"[+0-9() -]{7,25}", phone):
            flash("Enter a valid phone number.", "error")
            return redirect(url_for("customer_profile"))
        try:
            with get_db() as conn:
                conn.execute("UPDATE users SET name=%s,email=%s,phone=%s WHERE id=%s AND role='customer'", (name, email, phone or None, g.user["id"]))
            flash("Your profile has been updated.", "success")
        except psycopg.errors.UniqueViolation:
            flash("That email address is already associated with an account.", "error")
        return redirect(url_for("customer_profile"))
    return render_template("profile.html")


@app.route("/account/addresses", methods=["GET", "POST"])
@roles_required("customer")
def customer_addresses():
    if request.method == "POST":
        label = request.form.get("label", "Home").strip()[:40] or "Home"
        recipient = request.form.get("recipient_name", "").strip()[:100]
        phone = request.form.get("phone", "").strip()[:25]
        line1 = request.form.get("address_line1", "").strip()
        line2 = request.form.get("address_line2", "").strip()
        landmark = request.form.get("landmark", "").strip()
        city = request.form.get("city", "").strip()
        state = request.form.get("state", "Karnataka").strip()
        pincode = request.form.get("pincode", "").strip()
        make_default = request.form.get("is_default") == "on"
        if len(line1) < 4 or len(line1) > 180 or not city or not state or not re.fullmatch(r"\d{6}", pincode):
            flash("Enter a complete address and a valid six-digit PIN code.", "error")
            return redirect(url_for("customer_addresses"))
        if pincode not in SERVICE_PINCODES:
            flash("This PIN code is not currently in the configured EcoLift service area.", "error")
            return redirect(url_for("customer_addresses"))
        with get_db() as conn:
            existing = conn.execute("SELECT COUNT(*) AS n FROM customer_addresses WHERE customer_id=%s AND is_active=true", (g.user["id"],)).fetchone()["n"]
            default_flag = make_default or existing == 0
            if default_flag:
                conn.execute("UPDATE customer_addresses SET is_default=false WHERE customer_id=%s", (g.user["id"],))
            conn.execute("""INSERT INTO customer_addresses(customer_id,label,recipient_name,phone,address_line1,address_line2,
                landmark,city,state,pincode,is_default) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (g.user["id"], label, recipient or g.user["name"], phone or g.user.get("phone"), line1, line2 or None,
                 landmark or None, city, state, pincode, default_flag))
        flash("Address saved successfully.", "success")
        return redirect(url_for("customer_addresses"))
    addresses = get_customer_addresses(g.user["id"])
    return render_template("addresses.html", addresses=addresses)


@app.route("/account/addresses/<int:address_id>/edit", methods=["GET", "POST"])
@roles_required("customer")
def edit_address(address_id):
    with get_db() as conn:
        address = conn.execute("SELECT * FROM customer_addresses WHERE id=%s AND customer_id=%s AND is_active=true", (address_id, g.user["id"])).fetchone()
    if not address:
        abort(404)
    if request.method == "POST":
        label = request.form.get("label", "Home").strip()[:40] or "Home"
        recipient = request.form.get("recipient_name", "").strip()[:100]
        phone = request.form.get("phone", "").strip()[:25]
        line1 = request.form.get("address_line1", "").strip()
        line2 = request.form.get("address_line2", "").strip()
        landmark = request.form.get("landmark", "").strip()
        city = request.form.get("city", "").strip()
        state = request.form.get("state", "Karnataka").strip()
        pincode = request.form.get("pincode", "").strip()
        if len(line1) < 4 or len(line1) > 180 or not city or not state or not re.fullmatch(r"\d{6}", pincode):
            flash("Enter a complete address and a valid six-digit PIN code.", "error")
            return redirect(url_for("edit_address", address_id=address_id))
        if pincode not in SERVICE_PINCODES:
            flash("This PIN code is not currently in the configured EcoLift service area.", "error")
            return redirect(url_for("edit_address", address_id=address_id))
        with get_db() as conn:
            conn.execute("""UPDATE customer_addresses SET label=%s,recipient_name=%s,phone=%s,address_line1=%s,
                address_line2=%s,landmark=%s,city=%s,state=%s,pincode=%s,updated_at=now()
                WHERE id=%s AND customer_id=%s AND is_active=true""",
                (label, recipient or g.user["name"], phone or g.user.get("phone"), line1, line2 or None,
                 landmark or None, city, state, pincode, address_id, g.user["id"]))
        flash("Address updated successfully.", "success")
        return redirect(url_for("customer_addresses"))
    return render_template("address_edit.html", address=address)


@app.post("/account/addresses/<int:address_id>/default")
@roles_required("customer")
def set_default_address(address_id):
    with get_db() as conn:
        address = conn.execute("SELECT id FROM customer_addresses WHERE id=%s AND customer_id=%s AND is_active=true FOR UPDATE", (address_id, g.user["id"])).fetchone()
        if not address:
            abort(404)
        conn.execute("UPDATE customer_addresses SET is_default=false WHERE customer_id=%s", (g.user["id"],))
        conn.execute("UPDATE customer_addresses SET is_default=true,updated_at=now() WHERE id=%s", (address_id,))
    flash("Default address updated.", "success")
    return redirect(url_for("customer_addresses"))


@app.post("/account/addresses/<int:address_id>/delete")
@roles_required("customer")
def delete_address(address_id):
    with get_db() as conn:
        address = conn.execute("SELECT id,is_default FROM customer_addresses WHERE id=%s AND customer_id=%s AND is_active=true FOR UPDATE", (address_id, g.user["id"])).fetchone()
        if not address:
            abort(404)
        conn.execute("UPDATE customer_addresses SET is_active=false,is_default=false,updated_at=now() WHERE id=%s", (address_id,))
        if address["is_default"]:
            replacement = conn.execute("SELECT id FROM customer_addresses WHERE customer_id=%s AND is_active=true ORDER BY created_at DESC LIMIT 1", (g.user["id"],)).fetchone()
            if replacement:
                conn.execute("UPDATE customer_addresses SET is_default=true WHERE id=%s", (replacement["id"],))
    flash("Address removed from your address book.", "success")
    return redirect(url_for("customer_addresses"))


@app.route("/book", methods=["GET", "POST"])
@roles_required("customer")
def book():
    addresses = get_customer_addresses(g.user["id"])
    if not addresses:
        flash("Add a pickup address before creating a booking.", "info")
        return redirect(url_for("customer_addresses"))
    with get_db() as conn:
        categories = conn.execute("SELECT * FROM waste_categories WHERE is_active=true ORDER BY sort_order").fetchall()
    category_map = {item["code"]: item for item in categories}
    if request.method == "POST":
        try:
            address_id = int(request.form.get("address_id", "0"))
            kg = Decimal(request.form.get("weight", ""))
            day = date.fromisoformat(request.form.get("pickup_date", ""))
        except Exception:
            flash("Choose a saved address, valid quantity and pickup date.", "error")
            return redirect(url_for("book"))
        category_code = request.form.get("waste_type", "")
        slot = request.form.get("slot", "")
        idem = request.form.get("idempotency_key", "")
        category = category_map.get(category_code)
        address = next((a for a in addresses if a["id"] == address_id), None)
        if not address or not category:
            flash("Select a valid saved address and waste category.", "error")
            return redirect(url_for("book"))
        if kg <= 0 or kg > 100 or day < date.today() or day > date.today() + timedelta(days=30) or slot not in SLOTS:
            flash("Choose a date within the next 30 days, a valid time slot and weight up to 100 kg.", "error")
            return redirect(url_for("book"))
        if not idem or len(idem) > 100:
            flash("Refresh the booking page and try again.", "error")
            return redirect(url_for("book"))
        rate = Decimal(category["rate_per_kg"])
        total = (rate * kg).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        full_address = ", ".join(part for part in [address["address_line1"], address["address_line2"], address["landmark"], address["city"], address["state"]] if part)
        try:
            with get_db() as conn:
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{day.isoformat()}:{slot}",))
                existing = conn.execute("SELECT id FROM bookings WHERE idempotency_key=%s", (idem,)).fetchone()
                if existing:
                    flash("This booking was already submitted.", "info")
                    return redirect(url_for("dashboard"))
                count = conn.execute("SELECT COUNT(*) AS n FROM bookings WHERE pickup_date=%s AND slot=%s AND status NOT IN ('cancelled','rejected')", (day, slot)).fetchone()["n"]
                if count >= CAPACITY:
                    flash("That slot is full. Please choose another time.", "error")
                    return redirect(url_for("book"))
                booking = conn.execute("""INSERT INTO bookings(customer_id,address_id,pincode,address,waste_type,waste_label,weight_kg,
                    pickup_date,slot,price_inr,status,idempotency_key,gate_access,floor_number,special_instructions)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'requested',%s,%s,%s,%s) RETURNING id""",
                    (g.user["id"], address_id, address["pincode"], full_address, category_code, category["name"], kg,
                     day, slot, total, idem, request.form.get("gate_access", "").strip()[:180] or None,
                     request.form.get("floor_number", "").strip()[:40] or None,
                     request.form.get("special_instructions", "").strip()[:500] or None)).fetchone()
                conn.execute("INSERT INTO booking_events(booking_id,actor_id,old_status,new_status,note) VALUES(%s,%s,NULL,'requested','Booking created')", (booking["id"], g.user["id"]))
            flash(f"Booking #{booking['id']} received. Final service confirmation will appear here.", "success")
            return redirect(url_for("dashboard"))
        except Exception:
            app.logger.exception("Booking creation failed")
            flash("We couldn't place that booking. Please try again.", "error")
    return render_template("book.html", addresses=addresses, waste_types=categories, slots=SLOTS,
        min_date=date.today().isoformat(), max_date=(date.today() + timedelta(days=30)).isoformat(), idem=secrets.token_urlsafe(24))


@app.get("/admin")
@roles_required("admin")
def admin_dashboard():
    with get_db() as conn:
        bookings = conn.execute("""SELECT b.*,u.name AS customer_name,u.email AS customer_email,w.name AS worker_name
            FROM bookings b JOIN users u ON u.id=b.customer_id LEFT JOIN users w ON w.id=b.worker_id
            ORDER BY b.created_at DESC LIMIT 100""").fetchall()
        workers = conn.execute("SELECT id,name,email FROM users WHERE role='worker' AND is_active=true ORDER BY name").fetchall()
        stats = conn.execute("""SELECT COUNT(*) AS total,COUNT(*) FILTER (WHERE status='requested') AS requested,
            COUNT(*) FILTER (WHERE status='assigned') AS assigned,COUNT(*) FILTER (WHERE status='completed') AS completed FROM bookings""").fetchone()
    return render_template("admin.html", bookings=bookings, workers=workers, stats=stats)


@app.post("/admin/worker")
@roles_required("admin")
def create_worker():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if len(name) < 2 or "@" not in email or len(password) < 10:
        flash("Enter worker name, valid email and password of at least 10 characters.", "error")
        return redirect(url_for("admin_dashboard"))
    try:
        with get_db() as conn:
            conn.execute("INSERT INTO users(name,email,password_hash,role) VALUES(%s,%s,%s,'worker')", (name, email, generate_password_hash(password)))
        flash("Worker account created.", "success")
    except psycopg.errors.UniqueViolation:
        flash("That email is already registered.", "error")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/booking/<int:booking_id>")
@roles_required("admin")
def update_booking(booking_id):
    action = request.form.get("action")
    worker_id = request.form.get("worker_id") or None
    allowed = {"confirm": "confirmed", "assign": "assigned", "reject": "rejected", "cancel": "cancelled"}
    if action not in allowed:
        abort(400)
    with get_db() as conn:
        booking = conn.execute("SELECT * FROM bookings WHERE id=%s FOR UPDATE", (booking_id,)).fetchone()
        if not booking:
            abort(404)
        if action == "assign":
            worker = conn.execute("SELECT id FROM users WHERE id=%s AND role='worker' AND is_active=true", (worker_id,)).fetchone()
            if not worker:
                flash("Choose an active worker.", "error")
                return redirect(url_for("admin_dashboard"))
            busy = conn.execute("SELECT id FROM bookings WHERE worker_id=%s AND pickup_date=%s AND slot=%s AND status IN ('assigned','in_progress') AND id<>%s", (worker_id, booking["pickup_date"], booking["slot"], booking_id)).fetchone()
            if busy:
                flash("That worker already has a job in this slot.", "error")
                return redirect(url_for("admin_dashboard"))
        old = booking["status"]
        if old in ("completed", "rejected", "cancelled"):
            flash("This booking is already closed.", "error")
            return redirect(url_for("admin_dashboard"))
        conn.execute("UPDATE bookings SET status=%s,worker_id=%s,updated_at=now() WHERE id=%s", (allowed[action], worker_id if action == "assign" else booking["worker_id"], booking_id))
        conn.execute("INSERT INTO booking_events(booking_id,actor_id,old_status,new_status,note) VALUES(%s,%s,%s,%s,%s)", (booking_id, g.user["id"], old, allowed[action], "Admin action"))
    flash(f"Booking #{booking_id} updated.", "success")
    return redirect(url_for("admin_dashboard"))


@app.get("/worker")
@roles_required("worker")
def worker_dashboard():
    with get_db() as conn:
        bookings = conn.execute("""SELECT b.*,u.name AS customer_name,u.email AS customer_email FROM bookings b
            JOIN users u ON u.id=b.customer_id WHERE b.worker_id=%s ORDER BY b.pickup_date,b.slot""", (g.user["id"],)).fetchall()
    return render_template("worker.html", bookings=bookings)


@app.post("/worker/booking/<int:booking_id>")
@roles_required("worker")
def worker_update(booking_id):
    new_status = request.form.get("status")
    if new_status not in ("in_progress", "completed"):
        abort(400)
    with get_db() as conn:
        booking = conn.execute("SELECT * FROM bookings WHERE id=%s AND worker_id=%s FOR UPDATE", (booking_id, g.user["id"])).fetchone()
        if not booking:
            abort(404)
        allowed = {"assigned": "in_progress", "in_progress": "completed"}
        if allowed.get(booking["status"]) != new_status:
            abort(400, description="Invalid status transition.")
        conn.execute("UPDATE bookings SET status=%s,updated_at=now() WHERE id=%s", (new_status, booking_id))
        conn.execute("INSERT INTO booking_events(booking_id,actor_id,old_status,new_status,note) VALUES(%s,%s,%s,%s,%s)", (booking_id, g.user["id"], booking["status"], new_status, "Worker update"))
    flash("Job status updated.", "success")
    return redirect(url_for("worker_dashboard"))


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="You don't have permission to view this page."), 403


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="The page you're looking for doesn't exist."), 404


@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, message=getattr(error, "description", "Invalid request.")), 400


with app.app_context():
    if os.environ.get("DATABASE_URL"):
        try:
            init_db()
            bootstrap_admin()
        except Exception:
            app.logger.exception("Startup database initialization failed")

if __name__ == "__main__":
    app.run()
