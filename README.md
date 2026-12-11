# Examination Management Portal

A fresh, beginner-friendly Flask project for managing examinations.

## Technology
- Python and Flask
- SQLite using Python's built-in `sqlite3`
- HTML, Jinja2 and plain CSS
- No JavaScript and no Bootstrap

## Run on Pop!_OS / Ubuntu

```bash
cd EMP_Fresh
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

## Default administrator
- Username: `admin`
- Password: `Admin@123`

The database file `emp_data.db` and its tables are created automatically when the application starts.

Students and examiners can register from the registration page. Examiner accounts must be approved by the administrator before they can use the examiner dashboard.

## Main workflow
1. The administrator creates courses and examinations.
2. The administrator adds rubric criteria and approves examiners.
3. An approved examiner creates slots while the exam's slot-creation period is open.
4. Students book available slots while booking is open.
5. The examiner evaluates a booked student using the examination rubric.
6. The administrator publishes the result. Students can then view published results.

This is an educational local-demo project, not a production deployment.
