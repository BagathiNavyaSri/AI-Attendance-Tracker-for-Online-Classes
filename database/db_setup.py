from database.models import Database
import bcrypt

def init_admin_user():
    """Create default admin user if no users exist"""
    db = Database()
    conn = db.get_connection()
    cursor = conn.cursor()
    
    # Check if any users exist
    cursor.execute('SELECT COUNT(*) FROM users')
    count = cursor.fetchone()[0]
    
    if count == 0:
        # Create default admin user
        password = "admin123"  # Change this in production!
        salt = bcrypt.gensalt()
        password_hash = bcrypt.hashpw(password.encode('utf-8'), salt)
        
        cursor.execute('''
            INSERT INTO users (username, password_hash, full_name, email)
            VALUES (?, ?, ?, ?)
        ''', ('admin', password_hash, 'Administrator', 'admin@school.com'))
        
        conn.commit()
        print("✅ Default admin user created (username: admin, password: admin123)")
    
    conn.close()

if __name__ == '__main__':
    print("Initializing database...")
    db = Database()
    init_admin_user()
    print("✅ Database setup complete!")