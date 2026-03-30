import sqlite3
import random
import math
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'super_secret_key_for_flash_messages_rapid_rescue_2026'
DB_FILE = 'ambulance.db'

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Ambulance depot / driver base position (South Manhattan)
DRIVER_BASE_LAT = 40.7000
DRIVER_BASE_LNG = -74.0100


class User(UserMixin):
    def __init__(self, id, username, role, availability_status='available'):
        self.id = id
        self.username = username
        self.role = role
        self.availability_status = availability_status


@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    row = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    if row:
        try:
            avail = row['availability_status']
        except IndexError:
            avail = 'available'
        return User(id=row['id'], username=row['username'],
                    role=row['role'], availability_status=avail)
    return None


def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()

    conn.execute('''
        CREATE TABLE IF NOT EXISTS bookings (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_name    TEXT NOT NULL,
            phone_number    TEXT NOT NULL,
            pickup_location TEXT NOT NULL,
            destination     TEXT NOT NULL,
            emergency_type  TEXT NOT NULL,
            ambulance_type  TEXT NOT NULL,
            status          TEXT DEFAULT 'Pending',
            driver_id       INTEGER,
            current_lat     REAL,
            current_lng     REAL,
            pickup_lat      REAL,
            pickup_lng      REAL,
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            username            TEXT UNIQUE NOT NULL,
            password_hash       TEXT NOT NULL,
            role                TEXT NOT NULL DEFAULT 'user',
            availability_status TEXT NOT NULL DEFAULT 'available'
        )
    ''')

    # Safe migrations for existing databases
    for col_def in [
        'driver_id INTEGER',
        'pickup_lat REAL',
        'pickup_lng REAL',
        'current_lat REAL',
        'current_lng REAL',
    ]:
        try:
            conn.execute(f'ALTER TABLE bookings ADD COLUMN {col_def}')
        except sqlite3.OperationalError:
            pass

    try:
        conn.execute("ALTER TABLE users ADD COLUMN availability_status TEXT NOT NULL DEFAULT 'available'")
    except sqlite3.OperationalError:
        pass

    # Seed admin
    if not conn.execute("SELECT 1 FROM users WHERE username = 'admin'").fetchone():
        conn.execute(
            'INSERT INTO users (username, password_hash, role, availability_status) VALUES (?, ?, ?, ?)',
            ('admin', generate_password_hash('admin_password'), 'admin', 'available')
        )

    # Seed default driver
    if not conn.execute("SELECT 1 FROM users WHERE username = 'driver1'").fetchone():
        conn.execute(
            'INSERT INTO users (username, password_hash, role, availability_status) VALUES (?, ?, ?, ?)',
            ('driver1', generate_password_hash('driver_password'), 'driver', 'available')
        )

    conn.commit()
    conn.close()


init_db()


# ─── AUTH ROUTES ──────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username    = request.form['username']
        password    = request.form['password']
        driver_code = request.form.get('driver_code', '').strip()
        role        = 'driver' if driver_code == 'DRIVER2026' else 'user'

        conn = get_db_connection()
        if conn.execute('SELECT 1 FROM users WHERE username = ?', (username,)).fetchone():
            flash('Username already exists.', 'error')
            conn.close()
            return redirect(url_for('register'))

        conn.execute(
            'INSERT INTO users (username, password_hash, role, availability_status) VALUES (?, ?, ?, ?)',
            (username, generate_password_hash(password), role, 'available')
        )
        conn.commit()
        conn.close()
        flash(f'Registration successful! Role: {role}. Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        row = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()

        if row and check_password_hash(row['password_hash'], password):
            try:
                avail = row['availability_status']
            except IndexError:
                avail = 'available'
            user = User(id=row['id'], username=row['username'],
                        role=row['role'], availability_status=avail)
            login_user(user)
            flash('Logged in successfully.', 'success')
            if user.role == 'admin':
                return redirect(url_for('admin'))
            if user.role == 'driver':
                return redirect(url_for('driver_dashboard'))
            return redirect(request.args.get('next') or url_for('index'))

        flash('Invalid username or password.', 'error')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('index'))


# ─── BOOKING & TRACKING ROUTES ────────────────────────────────────────────────

@app.route('/book', methods=['GET', 'POST'])
def book():
    if request.method == 'POST':
        patient_name    = request.form['patient_name']
        phone_number    = request.form['phone_number']
        pickup_location = request.form['pickup_location']
        destination     = request.form['destination']
        emergency_type  = request.form['emergency_type']
        ambulance_type  = request.form['ambulance_type']

        if not all([patient_name, phone_number, pickup_location, destination, emergency_type, ambulance_type]):
            flash('Please fill out all required fields.', 'error')
            return redirect(url_for('book'))

        pickup_lat  = 40.7500 + random.uniform(-0.03, 0.03)
        pickup_lng  = -73.9800 + random.uniform(-0.03, 0.03)
        current_lat = DRIVER_BASE_LAT + random.uniform(-0.004, 0.004)
        current_lng = DRIVER_BASE_LNG + random.uniform(-0.004, 0.004)

        conn = get_db_connection()
        cursor = conn.execute('''
            INSERT INTO bookings
              (patient_name, phone_number, pickup_location, destination,
               emergency_type, ambulance_type, pickup_lat, pickup_lng, current_lat, current_lng)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (patient_name, phone_number, pickup_location, destination,
              emergency_type, ambulance_type,
              pickup_lat, pickup_lng, current_lat, current_lng))
        booking_id = cursor.lastrowid
        conn.commit()
        conn.close()

        flash('Booking submitted! A driver will be assigned shortly.', 'success')
        return redirect(url_for('confirmation', booking_id=booking_id))

    return render_template('book.html')


@app.route('/confirmation')
def confirmation():
    booking_id = request.args.get('booking_id', 0)
    return render_template('confirmation.html', booking_id=booking_id)


@app.route('/tracking/<int:booking_id>')
def tracking(booking_id):
    conn = get_db_connection()
    booking = conn.execute('SELECT * FROM bookings WHERE id = ?', (booking_id,)).fetchone()
    conn.close()
    if not booking:
        flash('Booking not found.', 'error')
        return redirect(url_for('index'))
    return render_template('tracking.html', booking=booking)


@app.route('/api/location/<int:booking_id>')
def api_location(booking_id):
    conn = get_db_connection()
    booking = conn.execute('SELECT * FROM bookings WHERE id = ?', (booking_id,)).fetchone()
    if not booking:
        conn.close()
        return jsonify({'error': 'Booking not found'}), 404

    current_lat = booking['current_lat'] or DRIVER_BASE_LAT
    current_lng = booking['current_lng'] or DRIVER_BASE_LNG
    dest_lat    = booking['pickup_lat']  or 40.7500
    dest_lng    = booking['pickup_lng']  or -73.9800
    status      = booking['status']

    if status == 'On the way':
        dist = math.hypot(dest_lat - current_lat, dest_lng - current_lng)
        if dist > 0.0018:
            step    = random.uniform(0.001, 0.002)
            new_lat = current_lat + (dest_lat - current_lat) / dist * step
            new_lng = current_lng + (dest_lng - current_lng) / dist * step
        else:
            new_lat, new_lng = current_lat, current_lng
        conn.execute(
            'UPDATE bookings SET current_lat = ?, current_lng = ? WHERE id = ?',
            (new_lat, new_lng, booking_id)
        )
        conn.commit()
    else:
        new_lat, new_lng = current_lat, current_lng

    conn.close()
    return jsonify({'lat': new_lat, 'lng': new_lng, 'status': status,
                    'dest_lat': dest_lat, 'dest_lng': dest_lng})


# ─── DRIVER ROUTES ────────────────────────────────────────────────────────────

def _get_driver_availability(driver_id):
    conn = get_db_connection()
    row = conn.execute('SELECT availability_status FROM users WHERE id = ?', (driver_id,)).fetchone()
    conn.close()
    try:
        return row['availability_status'] if row else 'available'
    except IndexError:
        return 'available'


@app.route('/driver')
@login_required
def driver_dashboard():
    if current_user.role != 'driver':
        flash('Access denied. Drivers only.', 'error')
        return redirect(url_for('index'))

    availability = _get_driver_availability(current_user.id)

    conn = get_db_connection()
    # Only show pending requests when driver is online and available
    pending = []
    if availability == 'available':
        pending = conn.execute(
            "SELECT * FROM bookings WHERE status = 'Pending' ORDER BY created_at DESC"
        ).fetchall()

    my_booking = conn.execute(
        "SELECT * FROM bookings WHERE driver_id = ? AND status IN ('Accepted', 'On the way') "
        "ORDER BY created_at DESC LIMIT 1",
        (current_user.id,)
    ).fetchone()
    conn.close()

    return render_template('driver.html',
                           pending=pending,
                           my_booking=my_booking,
                           availability=availability)


@app.route('/driver/toggle_availability', methods=['POST'])
@login_required
def toggle_availability():
    if current_user.role != 'driver':
        flash('Access denied.', 'error')
        return redirect(url_for('index'))

    availability = _get_driver_availability(current_user.id)

    if availability == 'busy':
        flash('Cannot go offline while on an active trip. Complete the trip first.', 'error')
        return redirect(url_for('driver_dashboard'))

    new_status = 'offline' if availability == 'available' else 'available'
    conn = get_db_connection()
    conn.execute('UPDATE users SET availability_status = ? WHERE id = ?',
                 (new_status, current_user.id))
    conn.commit()
    conn.close()

    if new_status == 'offline':
        flash('You are now Offline. You will not receive new emergency requests.', 'info')
    else:
        flash('You are now Online and Available for emergency requests.', 'success')

    return redirect(url_for('driver_dashboard'))


@app.route('/driver/accept/<int:booking_id>', methods=['POST'])
@login_required
def accept_booking(booking_id):
    if current_user.role != 'driver':
        flash('Only drivers can accept requests.', 'error')
        return redirect(url_for('index'))

    availability = _get_driver_availability(current_user.id)
    if availability != 'available':
        flash('You must be Online & Available to accept requests.', 'error')
        return redirect(url_for('driver_dashboard'))

    conn = get_db_connection()
    # Atomic update: only succeeds if booking is still Pending
    conn.execute(
        "UPDATE bookings SET status = 'Accepted', driver_id = ? "
        "WHERE id = ? AND status = 'Pending'",
        (current_user.id, booking_id)
    )
    conn.commit()

    booking = conn.execute('SELECT * FROM bookings WHERE id = ?', (booking_id,)).fetchone()

    if booking and booking['driver_id'] == current_user.id and booking['status'] == 'Accepted':
        # Mark driver as busy
        conn.execute("UPDATE users SET availability_status = 'busy' WHERE id = ?",
                     (current_user.id,))
        conn.commit()
        flash(f'Request #{booking_id} accepted! You are now assigned to this emergency.', 'success')
    else:
        flash('Request already accepted by another driver.', 'error')

    conn.close()
    return redirect(url_for('driver_dashboard'))


@app.route('/driver/start_trip/<int:booking_id>', methods=['POST'])
@login_required
def start_trip(booking_id):
    if current_user.role != 'driver':
        flash('Only drivers can start trips.', 'error')
        return redirect(url_for('index'))

    conn = get_db_connection()
    booking = conn.execute(
        "SELECT * FROM bookings WHERE id = ? AND driver_id = ? AND status = 'Accepted'",
        (booking_id, current_user.id)
    ).fetchone()

    if not booking:
        conn.close()
        flash('Invalid request or you are not the assigned driver.', 'error')
        return redirect(url_for('driver_dashboard'))

    start_lat = DRIVER_BASE_LAT + random.uniform(-0.003, 0.003)
    start_lng = DRIVER_BASE_LNG + random.uniform(-0.003, 0.003)
    conn.execute(
        "UPDATE bookings SET status = 'On the way', current_lat = ?, current_lng = ? WHERE id = ?",
        (start_lat, start_lng, booking_id)
    )
    conn.commit()
    conn.close()

    flash(f'Trip started for Booking #{booking_id}! Live tracking is now active.', 'success')
    return redirect(url_for('tracking', booking_id=booking_id))


@app.route('/driver/complete_trip/<int:booking_id>', methods=['POST'])
@login_required
def complete_trip(booking_id):
    if current_user.role != 'driver':
        flash('Only drivers can complete trips.', 'error')
        return redirect(url_for('index'))

    conn = get_db_connection()
    booking = conn.execute(
        "SELECT * FROM bookings WHERE id = ? AND driver_id = ? AND status = 'On the way'",
        (booking_id, current_user.id)
    ).fetchone()

    if not booking:
        conn.close()
        flash('Invalid request.', 'error')
        return redirect(url_for('driver_dashboard'))

    conn.execute("UPDATE bookings SET status = 'Completed' WHERE id = ?", (booking_id,))
    # Free the driver back to available
    conn.execute("UPDATE users SET availability_status = 'available' WHERE id = ?",
                 (current_user.id,))
    conn.commit()
    conn.close()

    flash(f'Booking #{booking_id} completed. You are now Available for new requests.', 'success')
    return redirect(url_for('driver_dashboard'))


@app.route('/api/pending_bookings')
@login_required
def api_pending_bookings():
    if current_user.role != 'driver':
        return jsonify({'error': 'Unauthorized'}), 403

    availability = _get_driver_availability(current_user.id)

    # Offline/busy drivers get no pending feed
    if availability != 'available':
        return jsonify({'count': 0, 'bookings': [], 'availability': availability})

    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, patient_name, emergency_type, pickup_location, created_at "
        "FROM bookings WHERE status = 'Pending' ORDER BY created_at DESC"
    ).fetchall()
    conn.close()

    return jsonify({
        'count':        len(rows),
        'bookings':     [dict(r) for r in rows],
        'availability': availability,
    })


# ─── ADMIN ROUTES ─────────────────────────────────────────────────────────────

@app.route('/admin')
@login_required
def admin():
    if current_user.role != 'admin':
        flash('Access denied. Admins only.', 'error')
        return redirect(url_for('index'))

    conn = get_db_connection()
    bookings = conn.execute('''
        SELECT b.*, u.username AS driver_name,
               u.availability_status AS driver_availability
        FROM bookings b
        LEFT JOIN users u ON b.driver_id = u.id
        ORDER BY b.created_at DESC
    ''').fetchall()

    drivers = conn.execute(
        "SELECT id, username, availability_status FROM users WHERE role = 'driver' ORDER BY username"
    ).fetchall()
    conn.close()

    return render_template('admin.html', bookings=bookings, drivers=drivers)


@app.route('/admin/update_status/<int:booking_id>', methods=['POST'])
@login_required
def update_status(booking_id):
    if current_user.role != 'admin':
        flash('Access denied. Admins only.', 'error')
        return redirect(url_for('index'))

    new_status = request.form['status']
    if new_status not in ['Pending', 'Accepted', 'On the way', 'Completed']:
        flash('Invalid status.', 'error')
        return redirect(url_for('admin'))

    conn = get_db_connection()
    conn.execute('UPDATE bookings SET status = ? WHERE id = ?', (new_status, booking_id))
    conn.commit()
    conn.close()
    flash(f'Booking #{booking_id} status updated to {new_status}', 'success')
    return redirect(url_for('admin'))


if __name__ == '__main__':
    app.run(debug=True, port=5000)
