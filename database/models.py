import sqlite3
import pickle
import numpy as np
from datetime import datetime
import os

class Database:
    def __init__(self, db_path='database/attendance.db'):
        self.db_path = db_path
        self.init_db()
    
    def get_connection(self):
        return sqlite3.connect(self.db_path)
    
    def init_db(self):
        """Create tables if they don't exist"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Teachers/Users table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Students table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT,
                face_encodings BLOB NOT NULL,
                photo_paths TEXT,
                registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                registered_by INTEGER,
                FOREIGN KEY (registered_by) REFERENCES users (id)
            )
        ''')
        
        # Attendance records table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                student_name TEXT NOT NULL,
                class_name TEXT DEFAULT 'Online Class',
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                marked_by INTEGER,
                confidence FLOAT,
                screenshot_path TEXT,
                FOREIGN KEY (student_id) REFERENCES students (student_id),
                FOREIGN KEY (marked_by) REFERENCES users (id)
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def add_user(self, username, password_hash, full_name, email):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                INSERT INTO users (username, password_hash, full_name, email)
                VALUES (?, ?, ?, ?)
            ''', (username, password_hash, full_name, email))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()
    
    def get_user_by_username(self, username):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        conn.close()
        return user
    
    def add_student(self, student_id, full_name, email, face_encodings, photo_paths, registered_by):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            encodings_blob = pickle.dumps(face_encodings)
            photo_paths_str = ','.join(photo_paths)
            
            cursor.execute('''
                INSERT INTO students (student_id, full_name, email, face_encodings, photo_paths, registered_by)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (student_id, full_name, email, encodings_blob, photo_paths_str, registered_by))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()
    
    def get_all_students(self, teacher_id=None):
        """Get students - if teacher_id provided, only show their students"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if teacher_id:
            cursor.execute('''
                SELECT student_id, full_name, email, registered_at 
                FROM students WHERE registered_by = ? 
                ORDER BY full_name
            ''', (teacher_id,))
        else:
            cursor.execute('''
                SELECT student_id, full_name, email, registered_at 
                FROM students ORDER BY full_name
            ''')
        
        students = cursor.fetchall()
        conn.close()
        return students
    
    def get_student_encodings(self, student_id):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT face_encodings FROM students WHERE student_id = ?', (student_id,))
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return pickle.loads(result[0])
        return None
    
    def get_all_face_encodings(self, teacher_id=None):
        """Get face encodings - if teacher_id provided, only their students"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if teacher_id:
            cursor.execute('''
                SELECT student_id, full_name, face_encodings FROM students 
                WHERE registered_by = ?
            ''', (teacher_id,))
        else:
            cursor.execute('''
                SELECT student_id, full_name, face_encodings FROM students
            ''')
        
        results = cursor.fetchall()
        conn.close()
        
        students_data = []
        for student_id, name, encodings_blob in results:
            encodings = pickle.loads(encodings_blob)
            students_data.append({
                'student_id': student_id,
                'name': name,
                'encodings': encodings
            })
        return students_data
    
    def mark_attendance(self, student_id, student_name, marked_by, confidence, screenshot_path=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        from datetime import datetime
        import pytz
        
        # Get India time (UTC+5:30)
        india_tz = pytz.timezone('Asia/Kolkata')
        current_time = datetime.now(india_tz)
        
        # Check if already marked in last 1 hour
        cursor.execute('''
            SELECT id FROM attendance 
            WHERE student_id = ? AND marked_by = ? AND timestamp > datetime('now', '-1 hour')
        ''', (student_id, marked_by))
        
        if cursor.fetchone():
            conn.close()
            return False
        
        cursor.execute('''
            INSERT INTO attendance (student_id, student_name, marked_by, confidence, screenshot_path, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (student_id, student_name, marked_by, confidence, screenshot_path, current_time))
        
        conn.commit()
        conn.close()
        return True
    
    def get_attendance_records(self, date=None, teacher_id=None):
        """Get attendance - if teacher_id provided, only their records"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if date and teacher_id:
            cursor.execute('''
                SELECT * FROM attendance 
                WHERE DATE(timestamp) = ? AND marked_by = ?
                ORDER BY timestamp DESC
            ''', (date, teacher_id))
        elif date:
            cursor.execute('''
                SELECT * FROM attendance 
                WHERE DATE(timestamp) = ?
                ORDER BY timestamp DESC
            ''', (date,))
        elif teacher_id:
            cursor.execute('''
                SELECT * FROM attendance 
                WHERE marked_by = ?
                ORDER BY timestamp DESC
            ''', (teacher_id,))
        else:
            cursor.execute('''
                SELECT * FROM attendance 
                ORDER BY timestamp DESC
            ''')
        
        records = cursor.fetchall()
        conn.close()
        return records
    
    def get_attendance_by_date_range(self, start_date, end_date, teacher_id=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if teacher_id:
            cursor.execute('''
                SELECT * FROM attendance 
                WHERE DATE(timestamp) BETWEEN ? AND ? AND marked_by = ?
                ORDER BY timestamp DESC
            ''', (start_date, end_date, teacher_id))
        else:
            cursor.execute('''
                SELECT * FROM attendance 
                WHERE DATE(timestamp) BETWEEN ? AND ?
                ORDER BY timestamp DESC
            ''', (start_date, end_date))
        
        records = cursor.fetchall()
        conn.close()
        return records