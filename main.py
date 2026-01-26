import os
import psycopg2
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
import firebase_admin
from firebase_admin import credentials, auth

app = Flask(__name__)
app.secret_key = "REPLACE_WITH_A_REAL_SECRET_KEY"  

def get_db_url():
    """
    Prioritizes the App Engine environment variable.
    Falls back to a local file for development.
    """
    db_url = os.environ.get("NEONDB_URL")
    
    if not db_url:
        try:
            with open("db_url.txt", "r") as f:
                db_url = f.read().strip() 
        except FileNotFoundError:
            pass 

    if not db_url:
        raise ValueError("Database URL not found in environment or local file.")

    return db_url

def get_db_connection():
    try:
        conn_string = get_db_url()
        return psycopg2.connect(conn_string)
    except Exception as e:
        print(f"Database Connection Error: {e}")
        raise e

firebaseCredFilename = "adminsdk.json"
if not firebase_admin._apps:
    cred = credentials.Certificate(firebaseCredFilename)
    firebase_admin.initialize_app(cred)

# ROUTES 

@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/register')
def register():
    firebase_conf = {
        "apiKey": "AIzaSyAz0rkLMexk1IWZ9fd6OGvmyJRi_wAf2iI",
        "authDomain": "cloud-project-notes.firebaseapp.com",
        "projectId": "cloud-project-notes",
        "storageBucket": "cloud-project-notes.firebasestorage.app",
        "messagingSenderId": "647594197509",
        "appId": "1:647594197509:web:b472d6f1979b4d40cc926c"
    }
    return render_template('register.html', firebase_conf=firebase_conf)

@app.route('/auth_sync', methods=['POST'])
def auth_sync():
    token = request.json.get('token')
    if not token:
        return jsonify({'error': 'No token provided'}), 400

    try:
        # Verify token with Firebase Admin
        decoded_token = auth.verify_id_token(token)
        uid = decoded_token['uid']
        email = decoded_token['email']

        # Sync to Neon Database
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Ensure table exists 
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                firebase_uid VARCHAR(128) UNIQUE NOT NULL,
                email VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Insert user 
        cur.execute("""
            INSERT INTO users (firebase_uid, email) 
            VALUES (%s, %s)
            ON CONFLICT (firebase_uid) DO NOTHING;
        """, (uid, email))
        
        conn.commit()
        cur.close()
        conn.close()

        session['user_uid'] = uid
        return jsonify({'status': 'success'}), 200

    except Exception as e:
        print(f"Sync Error: {e}")
        return jsonify({'error': str(e)}), 401

@app.route('/dashboard')
def dashboard():
    if 'user_uid' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html')

@app.route('/login')
def login():
    return render_template('login.html')

if __name__ == '__main__':
    app.run(debug=True, port=5000)