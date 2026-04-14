from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
import os
from werkzeug.utils import secure_filename
from datetime import datetime
import bcrypt

# Import our modules
from config import Config
from database.models import Database
from database.db_setup import init_admin_user
from utils.face_utils import FaceProcessor
from utils.auth_utils import hash_password, check_password, login_required
from utils.report_utils import generate_excel_report, generate_pdf_report, get_attendance_summary

# Initialize Flask app
app = Flask(__name__)
app.config.from_object(Config)
app.static_folder = 'static'

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize database
db = Database()
init_admin_user()

# Initialize face processor
face_processor = FaceProcessor(threshold=app.config['FACE_MATCH_THRESHOLD'])

# Home page
@app.route('/')
def index():
    return render_template('index.html')

# Login page
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = db.get_user_by_username(username)
        
        if user and check_password(password, user[2]):  # user[2] is password_hash
            session['user_id'] = user[0]
            session['username'] = user[1]
            session['full_name'] = user[3]
            session['is_admin'] = (username == 'admin')  # Only admin gets True
            
            flash(f'Welcome back, {user[3]}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

# Signup page
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        full_name = request.form.get('full_name')
        email = request.form.get('email')
        
        # Validation
        if password != confirm_password:
            flash('Passwords do not match', 'danger')
            return redirect(url_for('signup'))
        
        # Check if user exists
        existing_user = db.get_user_by_username(username)
        if existing_user:
            flash('Username already exists', 'danger')
            return redirect(url_for('signup'))
        
        # Hash password and create user
        password_hash = hash_password(password)
        user_id = db.add_user(username, password_hash, full_name, email)
        
        if user_id:
            flash('Account created successfully! Please login.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Error creating account. Email might already be registered.', 'danger')
            return redirect(url_for('signup'))
    
    return render_template('signup.html')

# Logout
@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out', 'info')
    return redirect(url_for('index'))

# Dashboard
@app.route('/dashboard')
@login_required
def dashboard():
    # Get recent attendance records (based on teacher)
    if session.get('is_admin'):
        recent_attendance = db.get_attendance_records()[:10]
        students = db.get_all_students()
    else:
        recent_attendance = db.get_attendance_records(teacher_id=session['user_id'])[:10]
        students = db.get_all_students(teacher_id=session['user_id'])
    
    student_count = len(students)
    
    # Get today's attendance count
    today = datetime.now().strftime('%Y-%m-%d')
    if session.get('is_admin'):
        today_attendance = db.get_attendance_records(date=today)
    else:
        today_attendance = db.get_attendance_records(date=today, teacher_id=session['user_id'])
    today_count = len(today_attendance)
    
    return render_template('dashboard.html', 
                          recent_attendance=recent_attendance,
                          student_count=student_count,
                          today_count=today_count)

# Register new student
@app.route('/register-student', methods=['GET', 'POST'])
@login_required
def register_student():
    if request.method == 'POST':
        student_id = request.form.get('student_id')
        full_name = request.form.get('full_name')
        email = request.form.get('email')
        
        # Check if files were uploaded
        if 'photos[]' not in request.files:
            flash('No photos uploaded', 'danger')
            return redirect(request.url)
        
        files = request.files.getlist('photos[]')
        
        # Validate number of photos
        if len(files) < app.config['REGISTRATION_PHOTOS_REQUIRED']:
            flash(f'Please upload at least {app.config["REGISTRATION_PHOTOS_REQUIRED"]} photos', 'danger')
            return redirect(request.url)
        
        # Save uploaded files
        photo_paths = []
        for file in files:
            if file and face_processor.allowed_file(file.filename):
                filename = secure_filename(f"{student_id}_{datetime.now().timestamp()}_{file.filename}")
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                photo_paths.append(filepath)
        
        # Process faces
        face_encodings = face_processor.register_student_faces(photo_paths)
        
        if len(face_encodings) < 1:
            flash('No faces detected in uploaded photos', 'danger')
            # Clean up uploaded files
            for path in photo_paths:
                if os.path.exists(path):
                    os.remove(path)
            return redirect(request.url)
        
        # Save to database
        success = db.add_student(
            student_id=student_id,
            full_name=full_name,
            email=email,
            face_encodings=face_encodings,
            photo_paths=photo_paths,
            registered_by=session['user_id']
        )
        
        if success:
            flash(f'Student {full_name} registered successfully!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Student ID already exists', 'danger')
            # Clean up uploaded files
            for path in photo_paths:
                if os.path.exists(path):
                    os.remove(path)
    
    return render_template('register_student.html', 
                         required_photos=app.config['REGISTRATION_PHOTOS_REQUIRED'])

# Take attendance page
@app.route('/take-attendance', methods=['GET', 'POST'])
@login_required
def take_attendance():
    if request.method == 'POST':
        # Check if screenshot was uploaded
        if 'screenshot' not in request.files:
            flash('No screenshot uploaded', 'danger')
            return redirect(request.url)
        
        file = request.files['screenshot']
        
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(request.url)
        
        if file and face_processor.allowed_file(file.filename):
            # Save screenshot
            filename = secure_filename(f"attendance_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg")
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            # Get all registered students' face encodings (based on teacher)
            if session.get('is_admin'):
                known_students = db.get_all_face_encodings()
            else:
                known_students = db.get_all_face_encodings(teacher_id=session['user_id'])
            
            if not known_students:
                flash('No students registered yet', 'warning')
                return redirect(url_for('register_student'))
            
            # Process screenshot
            identified = face_processor.process_screenshot(filepath, known_students)
            
            # Mark attendance for identified students
            marked_count = 0
            marked_ids = []
            for student in identified:
                success = db.mark_attendance(
                    student_id=student['student_id'],
                    student_name=student['name'],
                    marked_by=session['user_id'],
                    confidence=student['confidence'],
                    screenshot_path=filepath
                )
                if success:
                    marked_count += 1
                    marked_ids.append(student['student_id'])
            
            # Draw identified faces on image for preview
            output_path = filepath.replace('.jpg', '_marked.jpg')
            face_processor.draw_faces_on_image(filepath, identified, output_path)
            
            flash(f'Attendance marked for {marked_count} students', 'success')
            return render_template('attendance_result.html', 
                                 identified=identified,
                                 marked_count=marked_count,
                                 marked_ids=marked_ids,
                                 image_path=output_path,
                                 original_image=filepath)
    
    return render_template('take_attendance.html')

# View reports
@app.route('/view-reports')
@login_required
def view_reports():
    date = request.args.get('date')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    if session.get('is_admin'):
        if start_date and end_date:
            records = db.get_attendance_by_date_range(start_date, end_date)
        elif date:
            records = db.get_attendance_records(date=date)
        else:
            records = db.get_attendance_records()
    else:
        if start_date and end_date:
            records = db.get_attendance_by_date_range(start_date, end_date, teacher_id=session['user_id'])
        elif date:
            records = db.get_attendance_records(date=date, teacher_id=session['user_id'])
        else:
            records = db.get_attendance_records(teacher_id=session['user_id'])
    
    summary = get_attendance_summary(records)
    return render_template('view_reports.html', 
                         records=records,
                         summary=summary,
                         date=date,
                         start_date=start_date,
                         end_date=end_date)

# Export to Excel
@app.route('/export-excel')
@login_required
def export_excel():
    date = request.args.get('date')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    if session.get('is_admin'):
        if start_date and end_date:
            records = db.get_attendance_by_date_range(start_date, end_date)
        elif date:
            records = db.get_attendance_records(date=date)
        else:
            records = db.get_attendance_records()
    else:
        if start_date and end_date:
            records = db.get_attendance_by_date_range(start_date, end_date, teacher_id=session['user_id'])
        elif date:
            records = db.get_attendance_records(date=date, teacher_id=session['user_id'])
        else:
            records = db.get_attendance_records(teacher_id=session['user_id'])
    
    if not records:
        flash('No records to export', 'warning')
        return redirect(url_for('view_reports'))
    
    filename = generate_excel_report(records)
    return send_file(filename, as_attachment=True, download_name=filename)

# Export to PDF
@app.route('/export-pdf')
@login_required
def export_pdf():
    date = request.args.get('date')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    if session.get('is_admin'):
        if start_date and end_date:
            records = db.get_attendance_by_date_range(start_date, end_date)
        elif date:
            records = db.get_attendance_records(date=date)
        else:
            records = db.get_attendance_records()
    else:
        if start_date and end_date:
            records = db.get_attendance_by_date_range(start_date, end_date, teacher_id=session['user_id'])
        elif date:
            records = db.get_attendance_records(date=date, teacher_id=session['user_id'])
        else:
            records = db.get_attendance_records(teacher_id=session['user_id'])
    
    if not records:
        flash('No records to export', 'warning')
        return redirect(url_for('view_reports'))
    
    filename = generate_pdf_report(records)
    return send_file(filename, as_attachment=True, download_name=filename)

# List all students
@app.route('/students')
@login_required
def list_students():
    if session.get('is_admin'):
        students = db.get_all_students()
    else:
        students = db.get_all_students(teacher_id=session['user_id'])
    return render_template('students.html', students=students)

# API endpoint to get student details
@app.route('/api/student/<student_id>')
@login_required
def api_student_details(student_id):
    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        
        # Check if teacher has access (if not admin)
        if not session.get('is_admin'):
            cursor.execute('SELECT registered_by FROM students WHERE student_id = ?', (student_id,))
            result = cursor.fetchone()
            if not result or result[0] != session['user_id']:
                conn.close()
                return {'error': 'Access denied'}, 403
        
        # Get student details
        cursor.execute('''
            SELECT student_id, full_name, email, registered_at 
            FROM students WHERE student_id = ?
        ''', (student_id,))
        student = cursor.fetchone()
        
        # Get attendance count
        cursor.execute('''
            SELECT COUNT(*) FROM attendance WHERE student_id = ? AND marked_by = ?
        ''', (student_id, session['user_id']))
        attendance_count = cursor.fetchone()[0]
        
        conn.close()
        
        if student:
            return {
                'student_id': student[0],
                'full_name': student[1],
                'email': student[2],
                'registered_at': student[3],
                'attendance_count': attendance_count
            }
        else:
            return {'error': 'Student not found'}, 404
    except Exception as e:
        return {'error': str(e)}, 500

# Delete student
@app.route('/delete-student/<student_id>', methods=['POST'])
@login_required
def delete_student(student_id):
    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        
        # Check if teacher owns this student (if not admin)
        if not session.get('is_admin'):
            cursor.execute('SELECT registered_by FROM students WHERE student_id = ?', (student_id,))
            result = cursor.fetchone()
            if not result or result[0] != session['user_id']:
                flash('You can only delete students you registered', 'danger')
                conn.close()
                return redirect(url_for('list_students'))
        
        # Get photo paths
        cursor.execute('SELECT photo_paths FROM students WHERE student_id = ?', (student_id,))
        result = cursor.fetchone()
        
        if result and result[0]:
            photo_paths = result[0].split(',')
            for photo_path in photo_paths:
                try:
                    if os.path.exists(photo_path):
                        os.remove(photo_path)
                except:
                    pass
        
        # Delete attendance records
        cursor.execute('DELETE FROM attendance WHERE student_id = ?', (student_id,))
        cursor.execute('DELETE FROM students WHERE student_id = ?', (student_id,))
        
        conn.commit()
        conn.close()
        
        flash(f'Student {student_id} deleted successfully', 'success')
    except Exception as e:
        flash(f'Error deleting student: {str(e)}', 'danger')
    
    return redirect(url_for('list_students'))

# Delete all students (admin only)
@app.route('/delete-all-students', methods=['POST'])
@login_required
def delete_all_students():
    if not session.get('is_admin'):
        flash('Admin access required', 'danger')
        return redirect(url_for('list_students'))
    
    try:
        conn = db.get_connection()
        cursor = conn.cursor()
        
        # Delete all photo files
        cursor.execute('SELECT photo_paths FROM students')
        results = cursor.fetchall()
        for result in results:
            if result and result[0]:
                photo_paths = result[0].split(',')
                for photo_path in photo_paths:
                    try:
                        if os.path.exists(photo_path):
                            os.remove(photo_path)
                    except:
                        pass
        
        # Delete all attendance records
        cursor.execute('DELETE FROM attendance')
        
        # Delete all students
        cursor.execute('DELETE FROM students')
        
        conn.commit()
        conn.close()
        
        flash('All students and their attendance records deleted successfully!', 'success')
    except Exception as e:
        flash(f'Error deleting all students: {str(e)}', 'danger')
    
    return redirect(url_for('list_students'))

# Add context processor for templates
@app.context_processor
def utility_processor():
    from datetime import datetime
    return {'current_time': datetime.now()}

# Run the app
if __name__ == '__main__':
    app.run(debug=True)