import cv2
import numpy as np
import face_recognition
import os
from werkzeug.utils import secure_filename
import pickle

class FaceProcessor:
    def __init__(self, threshold=0.6):
        self.threshold = threshold
        # Load Haar Cascade for face detection
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        )
    
    def allowed_file(self, filename):
        """Check if file extension is allowed"""
        ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
        return '.' in filename and \
               filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    
    def detect_faces_in_image(self, image_path):
        """Detect faces in an image using Haar Cascade"""
        # Read image
        img = cv2.imread(image_path)
        if img is None:
            return [], None
        
        # Convert to grayscale for Haar Cascade
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Detect faces
        faces = self.face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(30, 30)
        )
        
        return faces, img
    
    def get_face_encodings_from_image(self, image_path):
        """Extract face encodings from an image using face_recognition"""
        # Load image
        img = face_recognition.load_image_file(image_path)
        
        # Detect face locations
        face_locations = face_recognition.face_locations(img)
        
        if not face_locations:
            return []
        
        # Get encodings for all faces
        face_encodings = face_recognition.face_encodings(img, face_locations)
        
        return face_encodings
    
    def register_student_faces(self, image_paths):
        """Process multiple images for student registration"""
        all_encodings = []
        
        for image_path in image_paths:
            encodings = self.get_face_encodings_from_image(image_path)
            if encodings:
                # Take the first face in each image
                all_encodings.append(encodings[0])
        
        return all_encodings
    
    def match_faces(self, unknown_encoding, known_students):
        """
        Match unknown face encoding against known students
        Returns: (student_id, student_name, confidence) or (None, None, None)
        """
        best_match = None
        best_distance = float('inf')
        
        for student in known_students:
            student_id = student['student_id']
            name = student['name']
            
            # Compare with all encodings of this student
            for known_encoding in student['encodings']:
                # Calculate Euclidean distance
                distance = np.linalg.norm(unknown_encoding - known_encoding)
                
                if distance < best_distance:
                    best_distance = distance
                    best_match = (student_id, name)
        
        # Check if best match is below threshold
        if best_match and best_distance < self.threshold:
            # Convert distance to confidence score (0-100%)
            confidence = max(0, min(100, (1 - best_distance/self.threshold) * 100))
            return best_match[0], best_match[1], confidence
        
        return None, None, None
    
    def process_screenshot(self, screenshot_path, known_students):
        """
        Process a screenshot to identify all students present
        Returns: List of identified students with confidence
        """
        # Load image
        img = face_recognition.load_image_file(screenshot_path)
        
        # Detect faces
        face_locations = face_recognition.face_locations(img)
        
        if not face_locations:
            return []
        
        # Get encodings for all faces
        face_encodings = face_recognition.face_encodings(img, face_locations)
        
        identified_students = []
        
        for encoding in face_encodings:
            student_id, name, confidence = self.match_faces(encoding, known_students)
            if student_id:
                identified_students.append({
                    'student_id': student_id,
                    'name': name,
                    'confidence': confidence,
                    'location': face_locations[len(identified_students)]  # Rough mapping
                })
        
        return identified_students
    
    def draw_faces_on_image(self, image_path, identified_students, output_path):
        """Draw rectangles and labels on identified faces"""
        img = cv2.imread(image_path)
        
        for student in identified_students:
            # Get face location
            top, right, bottom, left = student['location']
            
            # Draw rectangle
            cv2.rectangle(img, (left, top), (right, bottom), (0, 255, 0), 2)
            
            # Add label
            label = f"{student['name']} ({student['confidence']:.1f}%)"
            cv2.putText(img, label, (left, top-10), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
        
        # Save image
        cv2.imwrite(output_path, img)
        return output_path