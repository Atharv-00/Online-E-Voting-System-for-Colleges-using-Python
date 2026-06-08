from flask import Flask, render_template, request, redirect, session, send_file, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import csv
import os
import io

from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.lib.pagesizes import A4

app = Flask(__name__)
app.secret_key = "secretkey"

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ================= MODELS ================= #

class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50))
    password = db.Column(db.String(50))

class Voter(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    roll_no = db.Column(db.String(20), unique=True)
    password = db.Column(db.String(100))
    department = db.Column(db.String(50))
    voted = db.Column(db.Boolean, default=False)

class Candidate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    department = db.Column(db.String(100))
    position = db.Column(db.String(100))
    votes = db.Column(db.Integer, default=0)

class Schedule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    start_datetime = db.Column(db.DateTime)
    end_datetime = db.Column(db.DateTime)
    result_datetime = db.Column(db.DateTime)

# ================= LOAD CSV ================= #

def load_students():
    if not os.path.exists("students.csv"):
        return

    with open("students.csv", newline='') as file:
        reader = csv.DictReader(file)
        for row in reader:
            if not Voter.query.filter_by(roll_no=row['roll_no']).first():
                voter = Voter(
                    roll_no=row['roll_no'],
                    password=row['password'],
                    department=row['department']
                )
                db.session.add(voter)
        db.session.commit()

# ================= HOME ================= #

@app.route('/')
def home():
    return render_template("home.html")

# ================= ADMIN LOGIN ================= #

@app.route('/admin_login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        admin = Admin.query.filter_by(username=username, password=password).first()

        if admin:
            session['admin'] = admin.username
            flash("Welcome Admin!", "success")
            return redirect('/admin_dashboard')

        flash("Invalid username or password!", "error")
        return redirect('/admin_login')

    return render_template("admin_login.html")

@app.route('/admin_logout')
def admin_logout():
    session.pop('admin', None)
    flash("Logged out successfully!", "success")
    return redirect('/')

# ================= ADMIN DASHBOARD ================= #

@app.route('/admin_dashboard')
def admin_dashboard():
    if 'admin' not in session:
        return redirect('/admin_login')

    candidates = Candidate.query.all()
    schedule = Schedule.query.first()

    voted_voters = Voter.query.filter_by(voted=True).all()
    voted_count = len(voted_voters)

    voting_status = "Not Scheduled"

    if schedule:
        now = datetime.now()
        if now < schedule.start_datetime:
            voting_status = "Not Started"
        elif schedule.start_datetime <= now <= schedule.end_datetime:
            voting_status = "Active"
        else:
            voting_status = "Ended"

    return render_template(
        "admin_dashboard.html",
        candidates=candidates,
        schedule=schedule,
        voted_voters=voted_voters,
        voted_count=voted_count,
        voting_status=voting_status
    )

# ================= ADD CANDIDATE ================= #

@app.route('/add_candidate', methods=['POST'])
def add_candidate():
    if 'admin' not in session:
        return redirect('/admin_login')

    candidate = Candidate(
        name=request.form['name'],
        department=request.form['department'],
        position=request.form['position']
    )

    db.session.add(candidate)
    db.session.commit()

    flash("Candidate added successfully!", "success")
    return redirect('/admin_dashboard')

# ================= EDIT CANDIDATE ================= #

@app.route('/edit_candidate/<int:id>', methods=['GET', 'POST'])
def edit_candidate(id):
    if 'admin' not in session:
        return redirect('/admin_login')

    candidate = Candidate.query.get_or_404(id)

    if request.method == 'POST':
        candidate.name = request.form['name']
        candidate.department = request.form['department']
        candidate.position = request.form['position']
        db.session.commit()

        flash("Candidate updated successfully!", "success")
        return redirect('/admin_dashboard')

    return render_template('edit_candidate.html', candidate=candidate)

# ================= DELETE CANDIDATE ================= #

@app.route('/delete_candidate/<int:id>', methods=['POST'])
def delete_candidate(id):
    if 'admin' not in session:
        return redirect('/admin_login')

    candidate = Candidate.query.get_or_404(id)
    db.session.delete(candidate)
    db.session.commit()

    flash("Candidate deleted successfully!", "success")
    return redirect('/admin_dashboard')

# ================= SET / UPDATE SCHEDULE ================= #
@app.route('/set_schedule', methods=['POST'])
def set_schedule():
    if 'admin' not in session:
        return redirect('/admin_login')

    # Parse the new schedule from the form
    start = datetime.strptime(request.form['start_datetime'], '%Y-%m-%dT%H:%M')
    end = datetime.strptime(request.form['end_datetime'], '%Y-%m-%dT%H:%M')
    result = datetime.strptime(request.form['result_datetime'], '%Y-%m-%dT%H:%M')

    now = datetime.now()
    schedule = Schedule.query.first()

    # Validation
    if start <= now:
        flash("Start time must be in the future!", "error")
        return redirect('/admin_dashboard')

    if end <= start:
        flash("End time must be after start time!", "error")
        return redirect('/admin_dashboard')

    if result <= end:
        flash("Result time must be after end time!", "error")
        return redirect('/admin_dashboard')

    # If schedule exists, update it; otherwise, create new
    if not schedule:
        schedule = Schedule(start_datetime=start, end_datetime=end, result_datetime=result)
        db.session.add(schedule)
        flash("Schedule created successfully!", "success")
    else:
        schedule.start_datetime = start
        schedule.end_datetime = end
        schedule.result_datetime = result
        flash("Schedule updated successfully!", "success")

    db.session.commit()
    return redirect('/admin_dashboard')
# ================= VOTER LOGIN ================= #

@app.route('/voter_login', methods=['GET', 'POST'])
def voter_login():
    if request.method == 'POST':
        roll = request.form.get('roll_no')
        password = request.form.get('password')

        if not roll or not password:
            flash("Please fill all fields!", "error")
            return redirect('/voter_login')

        voter = Voter.query.filter_by(roll_no=roll, password=password).first()

        if voter:
            session['voter_id'] = voter.id
            return redirect('/vote')

        flash("Invalid Roll Number or Password!", "error")
        return redirect('/voter_login')

    return render_template('voter_login.html')

@app.route('/voter_logout')
def voter_logout():
    session.pop('voter_id', None)
    flash("Logged out successfully!", "success")
    return redirect('/')

# ================= VOTING ================= #

@app.route('/vote', methods=['GET', 'POST'])
def vote():

    if 'voter_id' not in session:
        return redirect('/voter_login')

    voter = Voter.query.get(session['voter_id'])
    schedule = Schedule.query.first()

    if not schedule:
        flash("Voting schedule not set by admin.", "error")
        return redirect('/')

    now = datetime.now()

    if now < schedule.start_datetime:
        flash("Voting has not started yet.", "error")
        return redirect('/')

    if now > schedule.end_datetime:
        flash("Voting has ended.", "error")
        return redirect('/')

    if voter.voted:
        flash("You have already voted.", "error")
        return redirect('/')

    candidates = Candidate.query.all()

    if request.method == 'POST':
        candidate_id = request.form.get('candidate')

        if not candidate_id:
            flash("Please select a candidate.", "error")
            return redirect('/vote')

        candidate = Candidate.query.get(candidate_id)

        if candidate:
            candidate.votes += 1
            voter.voted = True
            db.session.commit()

            session.pop('voter_id', None)
            flash("🎉 Vote submitted successfully!", "success")
            return redirect('/')

    return render_template("vote.html", candidates=candidates)

# ================= RESULT ================= #

@app.route('/result')
def result():
    schedule = Schedule.query.first()

    if not schedule:
        flash("Result not scheduled.", "error")
        return redirect('/')
    
    if datetime.now() < schedule.result_datetime:
            return render_template(
        "result.html",
        upcoming_result=True,
        result_time=schedule.result_datetime
    )

    candidates = Candidate.query.order_by(Candidate.votes.desc()).all()

    if not candidates:
        flash("No candidates available.", "error")
        return redirect('/')

    top_votes = candidates[0].votes
    winners = [c for c in candidates if c.votes == top_votes]
    is_tie = len(winners) > 1

    return render_template(
        "result.html",
        candidates=candidates,
        winners=winners,
        is_tie=is_tie,
        top_votes=top_votes
    )

# ================= RESTART ELECTION ================= #

@app.route('/restart_election', methods=['POST'])
def restart_election():
    if 'admin' not in session:
        return redirect('/admin_login')

    for c in Candidate.query.all():
        c.votes = 0

    for v in Voter.query.all():
        v.voted = False

    schedule = Schedule.query.first()
    if schedule:
        db.session.delete(schedule)

    db.session.commit()

    flash("Election restarted successfully!", "success")
    return redirect('/admin_dashboard')

# ================= STOP ELECTION ================= #
@app.route('/stop_election', methods=['POST'])
def stop_election():
    if 'admin' not in session:
        return redirect('/admin_login')

    schedule = Schedule.query.first()
    if not schedule:
        flash("No election is scheduled.", "error")
        return redirect('/admin_dashboard')

    now = datetime.now()
    if now > schedule.end_datetime:
        flash("Election has already ended.", "info")
        return redirect('/admin_dashboard')

    schedule.end_datetime = now
    db.session.commit()

    flash("Election stopped successfully!", "success")
    return redirect('/admin_dashboard')

# ================= DOWNLOAD PDF ================= #

@app.route('/download_result_pdf')
def download_result_pdf():

    if 'admin' not in session:
        return redirect('/admin_login')

    candidates = Candidate.query.order_by(Candidate.votes.desc()).all()
    voted_count = Voter.query.filter_by(voted=True).count()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    elements = []

    styles = getSampleStyleSheet()

    elements.append(Paragraph("Election Result Report", styles["Heading1"]))
    elements.append(Spacer(1, 0.3 * inch))
    elements.append(Paragraph(f"Total Votes Cast: {voted_count}", styles["Normal"]))
    elements.append(Spacer(1, 0.3 * inch))

    data = [["Name", "Department", "Position", "Votes"]]

    for c in candidates:
        data.append([c.name, c.department, c.position, str(c.votes)])

    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
        ('ALIGN', (3, 1), (3, -1), 'CENTER'),
    ]))

    elements.append(table)

    doc.build(elements)
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="Election_Result.pdf",
        mimetype='application/pdf'
    )

# ================= INIT ================= #

if __name__ == "__main__":
    with app.app_context():
        db.create_all()

        if not Admin.query.first():
            db.session.add(Admin(username="admin", password="admin123"))
            db.session.commit()

        load_students()

    app.run(debug=True)