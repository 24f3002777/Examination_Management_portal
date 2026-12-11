import sqlite3
from datetime import date, datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "emp-local-demo-key"
DB_NAME = "emp_data.db"


def connect_db():
    connection = sqlite3.connect(DB_NAME)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_database():
    db = connect_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            department TEXT,
            approved INTEGER DEFAULT 1,
            active INTEGER DEFAULT 1
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'Active'
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS exams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            exam_type TEXT NOT NULL,
            duration INTEGER NOT NULL,
            max_marks INTEGER NOT NULL,
            slot_start TEXT NOT NULL,
            slot_end TEXT NOT NULL,
            booking_start TEXT NOT NULL,
            booking_end TEXT NOT NULL,
            status TEXT DEFAULT 'Draft',
            FOREIGN KEY(course_id) REFERENCES courses(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS rubric_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id INTEGER NOT NULL,
            criterion TEXT NOT NULL,
            max_marks INTEGER NOT NULL,
            weightage REAL NOT NULL,
            FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE CASCADE
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS exam_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id INTEGER NOT NULL,
            examiner_id INTEGER NOT NULL,
            UNIQUE(exam_id, examiner_id),
            FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE CASCADE,
            FOREIGN KEY(examiner_id) REFERENCES users(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id INTEGER NOT NULL,
            examiner_id INTEGER NOT NULL,
            exam_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            status TEXT DEFAULT 'Available',
            FOREIGN KEY(exam_id) REFERENCES exams(id),
            FOREIGN KEY(examiner_id) REFERENCES users(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            slot_id INTEGER NOT NULL,
            booked_on TEXT NOT NULL,
            status TEXT DEFAULT 'Booked',
            FOREIGN KEY(student_id) REFERENCES users(id),
            FOREIGN KEY(slot_id) REFERENCES slots(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            examiner_id INTEGER NOT NULL,
            marks REAL NOT NULL,
            remarks TEXT,
            submitted INTEGER DEFAULT 1,
            published INTEGER DEFAULT 0,
            UNIQUE(booking_id),
            FOREIGN KEY(booking_id) REFERENCES bookings(id),
            FOREIGN KEY(examiner_id) REFERENCES users(id)
        )
    """)

    admin = db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
    if admin is None:
        db.execute(
            """INSERT INTO users
               (username, full_name, email, password, role, department, approved, active)
               VALUES (?, ?, ?, ?, ?, ?, 1, 1)""",
            ("admin", "Administrator", "admin@emp.local",
             generate_password_hash("Admin@123"), "Admin", "Examination Office")
        )

    db.commit()
    db.close()


def signed_in(role=None):
    if "user_id" not in session:
        flash("Please log in first.")
        return False
    if role and session.get("role") != role:
        flash("You do not have permission to open that page.")
        return False
    return True


def login_required(role=None):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not signed_in(role):
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped
    return decorate


@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        department = request.form.get("department", "").strip()

        if not all([username, full_name, email, password, role]):
            flash("Please complete all required fields.")
            return redirect(url_for("register"))
        if role not in ["Student", "Examiner"]:
            flash("Choose Student or Examiner.")
            return redirect(url_for("register"))
        if len(password) < 6:
            flash("Password must contain at least 6 characters.")
            return redirect(url_for("register"))

        db = connect_db()
        try:
            approved = 1 if role == "Student" else 0
            db.execute(
                """INSERT INTO users
                   (username, full_name, email, password, role, department, approved, active)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
                (username, full_name, email, generate_password_hash(password),
                 role, department, approved)
            )
            db.commit()
            flash("Registration completed. Examiner accounts need administrator approval.")
        except sqlite3.IntegrityError:
            flash("That username or email is already registered.")
        finally:
            db.close()
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        password = request.form.get("password", "")
        db = connect_db()
        person = db.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?",
            (identity, identity)
        ).fetchone()
        db.close()

        if person and check_password_hash(person["password"], password):
            if not person["active"]:
                flash("This account is inactive.")
            elif person["role"] == "Examiner" and not person["approved"]:
                flash("Your examiner account is waiting for approval.")
            else:
                session["user_id"] = person["id"]
                session["name"] = person["full_name"]
                session["role"] = person["role"]
                return redirect(url_for("dashboard"))
        else:
            flash("Incorrect username/email or password.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required()
def dashboard():
    db = connect_db()
    role = session["role"]
    user_id = session["user_id"]

    if role == "Admin":
        stats = {
            "Students": db.execute("SELECT COUNT(*) FROM users WHERE role='Student'").fetchone()[0],
            "Examiners": db.execute("SELECT COUNT(*) FROM users WHERE role='Examiner' AND approved=1").fetchone()[0],
            "Examinations": db.execute("SELECT COUNT(*) FROM exams").fetchone()[0],
            "Bookings": db.execute("SELECT COUNT(*) FROM bookings WHERE status='Booked'").fetchone()[0]
        }
        pending = db.execute(
            "SELECT id, full_name, email FROM users WHERE role='Examiner' AND approved=0"
        ).fetchall()
        db.close()
        return render_template("admin.html", stats=stats, pending=pending)

    if role == "Examiner":
        stats = {
            "Examinations": db.execute(
                "SELECT COUNT(DISTINCT exam_id) FROM slots WHERE examiner_id=?", (user_id,)
            ).fetchone()[0],
            "Slots": db.execute(
                "SELECT COUNT(*) FROM slots WHERE examiner_id=?", (user_id,)
            ).fetchone()[0],
            "Booked students": db.execute(
                """SELECT COUNT(*) FROM bookings b JOIN slots s ON b.slot_id=s.id
                   WHERE s.examiner_id=? AND b.status='Booked'""", (user_id,)
            ).fetchone()[0],
            "Pending evaluations": db.execute(
                """SELECT COUNT(*) FROM bookings b JOIN slots s ON b.slot_id=s.id
                   LEFT JOIN evaluations e ON e.booking_id=b.id
                   WHERE s.examiner_id=? AND b.status='Booked' AND e.id IS NULL""", (user_id,)
            ).fetchone()[0]
        }
        exams = db.execute(
            """SELECT DISTINCT e.* FROM exams e JOIN slots s ON s.exam_id=e.id
               WHERE s.examiner_id=? ORDER BY e.title""", (user_id,)
        ).fetchall()
        db.close()
        return render_template("examiner.html", stats=stats, exams=exams)

    stats = {
        "Available examinations": db.execute(
            "SELECT COUNT(*) FROM exams WHERE status!='Closed'"
        ).fetchone()[0],
        "My bookings": db.execute(
            "SELECT COUNT(*) FROM bookings WHERE student_id=? AND status='Booked'", (user_id,)
        ).fetchone()[0],
        "Published results": db.execute(
            """SELECT COUNT(*) FROM evaluations e JOIN bookings b ON e.booking_id=b.id
               WHERE b.student_id=? AND e.published=1""", (user_id,)
        ).fetchone()[0]
    }
    db.close()
    return render_template("student.html", stats=stats)


@app.route("/admin/courses", methods=["GET", "POST"])
@login_required("Admin")
def courses():
    db = connect_db()
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        if code and title:
            try:
                db.execute(
                    "INSERT INTO courses (code, title, description) VALUES (?, ?, ?)",
                    (code, title, description)
                )
                db.commit()
                flash("Course added.")
            except sqlite3.IntegrityError:
                flash("Course code already exists.")
        else:
            flash("Course code and name are required.")
    course_rows = db.execute("SELECT * FROM courses ORDER BY title").fetchall()
    db.close()
    return render_template("courses.html", courses=course_rows)


@app.route("/admin/courses/<int:course_id>/status", methods=["POST"])
@login_required("Admin")
def course_status(course_id):
    db = connect_db()
    db.execute(
        """UPDATE courses SET status =
           CASE WHEN status='Active' THEN 'Inactive' ELSE 'Active' END WHERE id=?""",
        (course_id,)
    )
    db.commit()
    db.close()
    return redirect(url_for("courses"))


@app.route("/admin/exams", methods=["GET", "POST"])
@login_required("Admin")
def examinations():
    db = connect_db()
    if request.method == "POST":
        values = (
            request.form.get("course_id"),
            request.form.get("title", "").strip(),
            request.form.get("exam_type"),
            request.form.get("duration"),
            request.form.get("max_marks"),
            request.form.get("slot_start"),
            request.form.get("slot_end"),
            request.form.get("booking_start"),
            request.form.get("booking_end")
        )
        try:
            if not all(values):
                raise ValueError
            if int(values[3]) <= 0 or int(values[4]) <= 0:
                raise ValueError
            if values[5] > values[6] or values[7] > values[8]:
                raise ValueError
            db.execute(
                """INSERT INTO exams
                   (course_id,title,exam_type,duration,max_marks,slot_start,slot_end,
                    booking_start,booking_end)
                   VALUES (?,?,?,?,?,?,?,?,?)""", values
            )
            db.commit()
            flash("Examination created.")
        except (ValueError, sqlite3.IntegrityError):
            flash("Check the examination details and date ranges.")
    course_rows = db.execute("SELECT * FROM courses WHERE status='Active'").fetchall()
    exam_rows = db.execute(
        """SELECT e.*, c.title AS course_title FROM exams e
           JOIN courses c ON c.id=e.course_id ORDER BY e.id DESC"""
    ).fetchall()
    db.close()
    return render_template("examinations.html", courses=course_rows, exams=exam_rows)


@app.route("/admin/exams/<int:exam_id>/status", methods=["POST"])
@login_required("Admin")
def exam_status(exam_id):
    new_status = request.form.get("status")
    if new_status not in ["Draft", "Slot Creation", "Booking Open", "Closed", "Completed"]:
        flash("Invalid examination status.")
        return redirect(url_for("examinations"))
    db = connect_db()
    db.execute("UPDATE exams SET status=? WHERE id=?", (new_status, exam_id))
    db.commit()
    db.close()
    return redirect(url_for("examinations"))


@app.route("/admin/exams/<int:exam_id>/rubric", methods=["GET", "POST"])
@login_required("Admin")
def rubric(exam_id):
    db = connect_db()
    exam = db.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone()
    if exam is None:
        db.close()
        flash("Examination not found.")
        return redirect(url_for("examinations"))
    if request.method == "POST":
        criterion = request.form.get("criterion", "").strip()
        try:
            points = int(request.form.get("max_marks", "0"))
            weight = float(request.form.get("weightage", "0"))
            if not criterion or points <= 0 or weight <= 0:
                raise ValueError
            db.execute(
                "INSERT INTO rubric_items (exam_id,criterion,max_marks,weightage) VALUES (?,?,?,?)",
                (exam_id, criterion, points, weight)
            )
            db.commit()
            flash("Rubric criterion added.")
        except ValueError:
            flash("Enter a criterion, positive marks and positive weightage.")
    items = db.execute(
        "SELECT * FROM rubric_items WHERE exam_id=? ORDER BY id", (exam_id,)
    ).fetchall()
    db.close()
    return render_template("rubric.html", exam=exam, items=items)


@app.route("/admin/examiners")
@login_required("Admin")
def examiners():
    db = connect_db()
    people = db.execute(
        "SELECT * FROM users WHERE role='Examiner' ORDER BY full_name"
    ).fetchall()
    db.close()
    return render_template("examiners.html", examiners=people)


@app.route("/admin/examiners/<int:person_id>/<action>", methods=["POST"])
@login_required("Admin")
def examiner_action(person_id, action):
    db = connect_db()
    if action == "approve":
        db.execute("UPDATE users SET approved=1 WHERE id=? AND role='Examiner'", (person_id,))
    elif action == "deactivate":
        db.execute("UPDATE users SET active=0 WHERE id=? AND role='Examiner'", (person_id,))
    elif action == "activate":
        db.execute("UPDATE users SET active=1 WHERE id=? AND role='Examiner'", (person_id,))
    db.commit()
    db.close()
    return redirect(url_for("examiners"))


@app.route("/admin/slots")
@login_required("Admin")
def all_slots():
    db = connect_db()
    rows = db.execute(
        """SELECT s.*, e.title AS exam_title, u.full_name AS examiner_name,
           (SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status='Booked') AS taken
           FROM slots s JOIN exams e ON e.id=s.exam_id
           JOIN users u ON u.id=s.examiner_id ORDER BY s.exam_date,s.start_time"""
    ).fetchall()
    db.close()
    return render_template("slots.html", slots=rows, admin_view=True)



@app.route("/admin/assignments", methods=["GET", "POST"])
@login_required("Admin")
def assignments():
    db = connect_db()
    if request.method == "POST":
        exam_id = request.form.get("exam_id")
        examiner_id = request.form.get("examiner_id")
        try:
            db.execute(
                "INSERT INTO exam_assignments (exam_id,examiner_id) VALUES (?,?)",
                (int(exam_id), int(examiner_id))
            )
            db.commit()
            flash("Examiner assigned to the examination.")
        except (ValueError, sqlite3.IntegrityError, TypeError):
            flash("Choose a valid examination and examiner. Duplicate assignments are not allowed.")
    exams = db.execute("SELECT * FROM exams ORDER BY title").fetchall()
    people = db.execute(
        "SELECT * FROM users WHERE role='Examiner' AND approved=1 AND active=1 ORDER BY full_name"
    ).fetchall()
    assigned = db.execute(
        """SELECT a.id,e.title AS exam_title,u.full_name AS examiner_name
           FROM exam_assignments a JOIN exams e ON e.id=a.exam_id
           JOIN users u ON u.id=a.examiner_id ORDER BY e.title,u.full_name"""
    ).fetchall()
    db.close()
    return render_template("assignments.html", exams=exams, examiners=people, assigned=assigned)


@app.route("/admin/assignments/<int:assignment_id>/remove", methods=["POST"])
@login_required("Admin")
def remove_assignment(assignment_id):
    db = connect_db()
    db.execute("DELETE FROM exam_assignments WHERE id=?", (assignment_id,))
    db.commit()
    db.close()
    return redirect(url_for("assignments"))


@app.route("/admin/bookings")
@login_required("Admin")
def admin_bookings():
    db = connect_db()
    rows = db.execute(
        """SELECT b.id,b.status,st.full_name AS student_name,e.title AS exam_title,
           s.exam_date,s.start_time,s.id AS slot_id
           FROM bookings b JOIN users st ON st.id=b.student_id
           JOIN slots s ON s.id=b.slot_id JOIN exams e ON e.id=s.exam_id
           ORDER BY s.exam_date,s.start_time"""
    ).fetchall()
    db.close()
    return render_template("admin_bookings.html", bookings=rows)


@app.route("/admin/bookings/<int:booking_id>/move", methods=["POST"])
@login_required("Admin")
def move_booking(booking_id):
    new_slot = request.form.get("new_slot")
    db = connect_db()
    booking = db.execute(
        "SELECT * FROM bookings WHERE id=? AND status='Booked'", (booking_id,)
    ).fetchone()
    target = db.execute(
        "SELECT * FROM slots WHERE id=? AND status='Available'", (new_slot,)
    ).fetchone()
    if booking and target:
        old_exam = db.execute(
            "SELECT exam_id FROM slots WHERE id=?", (booking["slot_id"],)
        ).fetchone()
        occupied = db.execute(
            "SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status='Booked'",
            (target["id"],)
        ).fetchone()[0]
        if old_exam and old_exam["exam_id"] == target["exam_id"] and occupied < target["capacity"]:
            db.execute("UPDATE bookings SET slot_id=? WHERE id=?", (target["id"], booking_id))
            db.commit()
            flash("Booking moved to the selected slot.")
        else:
            flash("The new slot must belong to the same examination and have a free seat.")
    else:
        flash("Booking or destination slot was not found.")
    db.close()
    return redirect(url_for("admin_bookings"))


@app.route("/examiner/slots", methods=["GET", "POST"])
@login_required("Examiner")
def examiner_slots():
    db = connect_db()
    person_id = session["user_id"]
    if request.method == "POST":
        exam_id = request.form.get("exam_id")
        day = request.form.get("exam_date")
        start = request.form.get("start_time")
        finish = request.form.get("end_time")
        try:
            capacity = int(request.form.get("capacity", "0"))
            exam = db.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone()
            assignment = db.execute(
                "SELECT id FROM exam_assignments WHERE exam_id=? AND examiner_id=?",
                (exam_id, person_id)
            ).fetchone()
            if not exam or not assignment or exam["status"] != "Slot Creation":
                raise ValueError
            if not (exam["slot_start"] <= date.today().isoformat() <= exam["slot_end"]):
                raise ValueError
            if not day or day < date.today().isoformat() or not start or not finish or start >= finish or capacity < 1:
                raise ValueError
            db.execute(
                """INSERT INTO slots
                   (exam_id,examiner_id,exam_date,start_time,end_time,capacity)
                   VALUES (?,?,?,?,?,?)""",
                (exam_id, person_id, day, start, finish, capacity)
            )
            db.commit()
            flash("Slot created.")
        except (ValueError, TypeError):
            flash("Slot could not be created. Check the exam period, date, time and capacity.")
    exam_rows = db.execute(
        """SELECT e.* FROM exams e JOIN exam_assignments a ON a.exam_id=e.id
           WHERE a.examiner_id=? AND e.status='Slot Creation' ORDER BY e.title""",
        (person_id,)
    ).fetchall()
    slot_rows = db.execute(
        """SELECT s.*, e.title AS exam_title,
           (SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status='Booked') AS taken
           FROM slots s JOIN exams e ON e.id=s.exam_id
           WHERE s.examiner_id=? ORDER BY s.exam_date,s.start_time""", (person_id,)
    ).fetchall()
    db.close()
    return render_template("slots.html", slots=slot_rows, exams=exam_rows, admin_view=False)


@app.route("/student/exams")
@login_required("Student")
def student_exams():
    db = connect_db()
    rows = db.execute(
        """SELECT e.*, c.title AS course_title FROM exams e
           JOIN courses c ON c.id=e.course_id WHERE e.status IN ('Booking Open','Slot Creation')
           ORDER BY e.title"""
    ).fetchall()
    db.close()
    return render_template("student_exams.html", exams=rows)


@app.route("/student/slots/<int:exam_id>")
@login_required("Student")
def student_slots(exam_id):
    db = connect_db()
    exam = db.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone()
    if exam is None:
        db.close()
        flash("Examination not found.")
        return redirect(url_for("student_exams"))
    rows = db.execute(
        """SELECT s.*, u.full_name AS examiner_name,
           (SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status='Booked') AS taken
           FROM slots s JOIN users u ON u.id=s.examiner_id
           WHERE s.exam_id=? AND s.status='Available' ORDER BY s.exam_date,s.start_time""",
        (exam_id,)
    ).fetchall()
    db.close()
    return render_template("student_slots.html", exam=exam, slots=rows)


@app.route("/student/book/<int:slot_id>", methods=["POST"])
@login_required("Student")
def book_slot(slot_id):
    db = connect_db()
    slot = db.execute(
        """SELECT s.*, e.booking_start, e.booking_end, e.status AS exam_status
           FROM slots s JOIN exams e ON e.id=s.exam_id WHERE s.id=?""", (slot_id,)
    ).fetchone()
    today = date.today().isoformat()
    taken = db.execute(
        "SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status='Booked'", (slot_id,)
    ).fetchone()[0]
    duplicate = db.execute(
        """SELECT b.id FROM bookings b JOIN slots s ON s.id=b.slot_id
           WHERE b.student_id=? AND s.exam_id=? AND b.status='Booked'""",
        (session["user_id"], slot["exam_id"] if slot else -1)
    ).fetchone()
    if (slot and slot["exam_status"] == "Booking Open"
        and slot["booking_start"] <= today <= slot["booking_end"]
        and slot["exam_date"] >= today and taken < slot["capacity"] and not duplicate):
        db.execute(
            "INSERT INTO bookings (student_id,slot_id,booked_on) VALUES (?,?,?)",
            (session["user_id"], slot_id, datetime.now().isoformat(timespec="minutes"))
        )
        db.commit()
        flash("Your slot has been booked.")
    else:
        flash("Booking is unavailable, full, outside the booking period, or you already booked this exam.")
    db.close()
    return redirect(url_for("student_bookings"))


@app.route("/student/bookings")
@login_required("Student")
def student_bookings():
    db = connect_db()
    rows = db.execute(
        """SELECT b.*, e.title AS exam_title, s.exam_date,s.start_time,s.end_time,
           u.full_name AS examiner_name
           FROM bookings b JOIN slots s ON s.id=b.slot_id
           JOIN exams e ON e.id=s.exam_id JOIN users u ON u.id=s.examiner_id
           WHERE b.student_id=? ORDER BY b.booked_on DESC""", (session["user_id"],)
    ).fetchall()
    db.close()
    return render_template("bookings.html", bookings=rows)


@app.route("/student/cancel/<int:booking_id>", methods=["POST"])
@login_required("Student")
def cancel_booking(booking_id):
    db = connect_db()
    row = db.execute(
        """SELECT b.*, s.exam_date, e.booking_end FROM bookings b
           JOIN slots s ON s.id=b.slot_id JOIN exams e ON e.id=s.exam_id
           WHERE b.id=? AND b.student_id=?""", (booking_id, session["user_id"])
    ).fetchone()
    if row and row["status"] == "Booked" and date.today().isoformat() <= row["booking_end"] and row["exam_date"] > date.today().isoformat():
        db.execute("UPDATE bookings SET status='Cancelled' WHERE id=?", (booking_id,))
        db.commit()
        flash("Booking cancelled.")
    else:
        flash("This booking can no longer be cancelled.")
    db.close()
    return redirect(url_for("student_bookings"))


@app.route("/examiner/students")
@login_required("Examiner")
def examiner_students():
    db = connect_db()
    rows = db.execute(
        """SELECT b.id AS booking_id,b.status,e.title AS exam_title,
           s.exam_date,s.start_time,st.full_name AS student_name,st.email,
           ev.id AS evaluation_id
           FROM bookings b JOIN slots s ON s.id=b.slot_id
           JOIN exams e ON e.id=s.exam_id JOIN users st ON st.id=b.student_id
           LEFT JOIN evaluations ev ON ev.booking_id=b.id
           WHERE s.examiner_id=? AND b.status='Booked'
           ORDER BY s.exam_date,s.start_time""", (session["user_id"],)
    ).fetchall()
    db.close()
    return render_template("examiner_students.html", students=rows)


@app.route("/examiner/evaluate/<int:booking_id>", methods=["GET", "POST"])
@login_required("Examiner")
def evaluate(booking_id):
    db = connect_db()
    booking = db.execute(
        """SELECT b.*, s.examiner_id, e.id AS exam_id, e.title AS exam_title,
           st.full_name AS student_name
           FROM bookings b JOIN slots s ON s.id=b.slot_id
           JOIN exams e ON e.id=s.exam_id JOIN users st ON st.id=b.student_id
           WHERE b.id=?""", (booking_id,)
    ).fetchone()
    if not booking or booking["examiner_id"] != session["user_id"]:
        db.close()
        flash("Booking not found for your account.")
        return redirect(url_for("examiner_students"))
    criteria = db.execute(
        "SELECT * FROM rubric_items WHERE exam_id=? ORDER BY id", (booking["exam_id"],)
    ).fetchall()
    if request.method == "POST":
        try:
            total = 0.0
            for item in criteria:
                score = float(request.form.get("mark_" + str(item["id"]), "0"))
                if score < 0 or score > item["max_marks"]:
                    raise ValueError
                total += (score / item["max_marks"]) * item["weightage"]
            remarks = request.form.get("remarks", "").strip()
            old = db.execute("SELECT id FROM evaluations WHERE booking_id=?", (booking_id,)).fetchone()
            if old:
                db.execute(
                    "UPDATE evaluations SET marks=?,remarks=?,examiner_id=?,submitted=1 WHERE booking_id=?",
                    (total, remarks, session["user_id"], booking_id)
                )
            else:
                db.execute(
                    "INSERT INTO evaluations (booking_id,examiner_id,marks,remarks) VALUES (?,?,?,?)",
                    (booking_id, session["user_id"], total, remarks)
                )
            db.commit()
            flash("Evaluation submitted for administrator review.")
            db.close()
            return redirect(url_for("examiner_students"))
        except ValueError:
            flash("Marks must be numeric and within each criterion's limit.")
    db.close()
    return render_template("evaluate.html", booking=booking, criteria=criteria)


@app.route("/admin/results")
@login_required("Admin")
def results_admin():
    db = connect_db()
    rows = db.execute(
        """SELECT ev.id,ev.marks,ev.remarks,ev.published,b.id AS booking_id,
           st.full_name AS student_name,e.title AS exam_title
           FROM evaluations ev JOIN bookings b ON b.id=ev.booking_id
           JOIN users st ON st.id=b.student_id JOIN slots s ON s.id=b.slot_id
           JOIN exams e ON e.id=s.exam_id ORDER BY ev.id DESC"""
    ).fetchall()
    db.close()
    return render_template("results_admin.html", results=rows)


@app.route("/admin/results/<int:evaluation_id>/publish", methods=["POST"])
@login_required("Admin")
def publish_result(evaluation_id):
    db = connect_db()
    db.execute("UPDATE evaluations SET published=1 WHERE id=?", (evaluation_id,))
    db.commit()
    db.close()
    flash("Result published.")
    return redirect(url_for("results_admin"))


@app.route("/student/results")
@login_required("Student")
def student_results():
    db = connect_db()
    rows = db.execute(
        """SELECT ev.marks,ev.remarks,e.title AS exam_title
           FROM evaluations ev JOIN bookings b ON b.id=ev.booking_id
           JOIN slots s ON s.id=b.slot_id JOIN exams e ON e.id=s.exam_id
           WHERE b.student_id=? AND ev.published=1 ORDER BY e.title""",
        (session["user_id"],)
    ).fetchall()
    db.close()
    return render_template("student_results.html", results=rows)


if __name__ == "__main__":
    create_database()
    app.run(debug=True)
