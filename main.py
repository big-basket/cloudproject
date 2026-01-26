import os
import psycopg2
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
import firebase_admin
from firebase_admin import credentials, auth, firestore
import requests
from flask_wtf.csrf import CSRFProtect

firebaseConfigData = {
    "apiKey": "AIzaSyAz0rkLMexk1IWZ9fd6OGvmyJRi_wAf2iI",
    "authDomain": "cloud-project-notes.firebaseapp.com",
    "projectId": "cloud-project-notes",
    "storageBucket": "cloud-project-notes.firebasestorage.app",
    "messagingSenderId": "647594197509",
    "appId": "1:647594197509:web:b472d6f1979b4d40cc926c"
}

app = Flask(__name__)
csrf = CSRFProtect(app)
app.config['SESSION_COOKIE_SECURE'] = True  
app.config['SESSION_COOKIE_HTTPONLY'] = True 
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax' 
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev_key_for_testing_only")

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

db = firestore.client()

# ROUTES 

@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'user_uid' not in session:
        return redirect(url_for('login'))

    if 'file' not in request.files:
        return "No file part"
        
    file = request.files['file']
    if file.filename == '':
        return "No selected file"

    try:
        # A. Read file content
        file_content = file.read().decode('utf-8')

        # --- NEW CODE: CALL CLOUD FUNCTION ---
        word_count = 0 
        sentiment = 0.0 # Default if analysis fails
        
        try:
            analyzer_url = "https://europe-west2-cloudproject-478717.cloudfunctions.net/analyze_note"
            
            # Send the text to the function
            response = requests.post(analyzer_url, json={"content": file_content})
            
            if response.status_code == 200:
                data = response.json()
                word_count = data.get('word_count', 0)
                sentiment = data.get('sentiment_score', 0.0)
                print(f"Analysis success: {word_count} words, {sentiment} score")
            else:
                print("Analyzer Error:", response.text)
        except Exception as e:
            print(f"Failed to call cloud function: {e}")
        # -------------------------------------
        
        # B. Save to Firebase (NoSQL)
        doc_ref = db.collection('note_contents').document()
        doc_ref.set({
            'content': file_content,
            'original_name': file.filename
        })
        
        firebase_doc_id = doc_ref.id 

        # C. Save to Neon (SQL)
        conn = get_db_connection()
        cur = conn.cursor()
        
        cur.execute("SELECT id FROM users WHERE firebase_uid = %s", (session['user_uid'],))
        sql_user_id = cur.fetchone()[0]
        
        # Ensure the table has the new columns (Run this safely every time)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS notes_metadata (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                firebase_ref_id VARCHAR(255) NOT NULL UNIQUE,
                filename VARCHAR(255) NOT NULL,
                word_count INTEGER DEFAULT 0,
                sentiment_score REAL DEFAULT 0.0,
                upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # Migration: Add columns to existing table if they don't exist
        try:
            cur.execute("ALTER TABLE notes_metadata ADD COLUMN IF NOT EXISTS word_count INTEGER DEFAULT 0;")
            cur.execute("ALTER TABLE notes_metadata ADD COLUMN IF NOT EXISTS sentiment_score REAL DEFAULT 0.0;")
        except Exception as e:
            conn.rollback() # If error, rollback and continue
        
        # Insert with the new data
        cur.execute("""
            INSERT INTO notes_metadata (user_id, firebase_ref_id, filename, word_count, sentiment_score)
            VALUES (%s, %s, %s, %s, %s);
        """, (sql_user_id, firebase_doc_id, file.filename, word_count, sentiment))
        
        conn.commit()
        cur.close()
        conn.close()
        
        return redirect(url_for('dashboard'))

    except Exception as e:
        print(e)
        return f"Upload Failed: {str(e)}"
    
@app.route('/register')
def register():
    return render_template('register.html', firebase_conf=firebaseConfigData)

@app.route('/auth_sync', methods=['POST'])
@csrf.exempt
def auth_sync():
    token = request.json.get('token')
    if not token:
        return jsonify({'error': 'No token provided'}), 400

    try:
        decoded_token = auth.verify_id_token(token)
        uid = decoded_token['uid']
        email = decoded_token['email']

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

    user_uid = session['user_uid']
    
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        
        cur.execute("SELECT id FROM users WHERE firebase_uid = %s", (user_uid,))
        user_row = cur.fetchone()
        
        if not user_row:
            return redirect(url_for('logout')) 
            
        sql_user_id = user_row[0]
      
        cur.execute("""
            SELECT id, filename, upload_date, word_count, sentiment_score 
            FROM notes_metadata 
            WHERE user_id = %s 
            ORDER BY upload_date DESC;
        """, (sql_user_id,))
        
        rows = cur.fetchall()
        
        notes = []
        for row in rows:
            notes.append({
                'id': row[0],
                'filename': row[1],
                'upload_date': row[2].strftime('%Y-%m-%d %H:%M'),
                'word_count': row[3],
                'sentiment': row[4] if row[4] is not None else 0.0 
            })
        cur.close()
        conn.close()
        
        return render_template('dashboard.html', notes=notes)

    except Exception as e:
        return f"Error loading dashboard: {str(e)}"

@app.route('/get_note/<int:note_id>')
def get_note(note_id):
    if 'user_uid' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("SELECT id FROM users WHERE firebase_uid = %s", (session['user_uid'],))
        user_row = cur.fetchone()
        if not user_row:
            return jsonify({'error': 'User not found'}), 404
        sql_user_id = user_row[0]

        cur.execute("""
            SELECT filename, firebase_ref_id 
            FROM notes_metadata 
            WHERE id = %s AND user_id = %s
        """, (note_id, sql_user_id))
        
        note_row = cur.fetchone()
        cur.close()
        conn.close()

        if not note_row:
            return jsonify({'error': 'Note not found'}), 404

        filename = note_row[0]
        firebase_ref_id = note_row[1]

        doc_ref = db.collection('note_contents').document(firebase_ref_id)
        doc = doc_ref.get()

        if doc.exists:
            content = doc.to_dict().get('content', '')
            return jsonify({'filename': filename, 'content': content})
        else:
            return jsonify({'error': 'Content missing in Firebase'}), 404

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    

@app.route('/delete_note/<int:note_id>', methods=['POST'])
def delete_note(note_id):
    if 'user_uid' not in session:
        return redirect(url_for('login'))

    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("SELECT id FROM users WHERE firebase_uid = %s", (session['user_uid'],))
        user_row = cur.fetchone()
        if not user_row:
            return "User not found", 404
        sql_user_id = user_row[0]

        cur.execute("SELECT firebase_ref_id FROM notes_metadata WHERE id = %s AND user_id = %s", (note_id, sql_user_id))
        row = cur.fetchone()

        if row:
            firebase_ref_id = row[0]

            try:
                db.collection('note_contents').document(firebase_ref_id).delete()
            except Exception as e:
                print(f"Warning: Firebase delete failed or doc missing: {e}")

            cur.execute("DELETE FROM notes_metadata WHERE id = %s", (note_id,))
            conn.commit()
            flash("Note deleted successfully.")
        
        cur.close()
        conn.close()
        return redirect(url_for('dashboard'))

    except Exception as e:
        return f"Delete failed: {str(e)}"
    

@app.route('/rename_note', methods=['POST'])
def rename_note():
    if 'user_uid' not in session:
        return redirect(url_for('login'))

    note_id = request.form.get('note_id')
    new_filename = request.form.get('new_filename')

    if not note_id or not new_filename:
        return "Missing data", 400

    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("SELECT id FROM users WHERE firebase_uid = %s", (session['user_uid'],))
        user_row = cur.fetchone()
        if not user_row:
            return "User not found", 404
        sql_user_id = user_row[0]

        cur.execute("""
            UPDATE notes_metadata 
            SET filename = %s 
            WHERE id = %s AND user_id = %s
        """, (new_filename, note_id, sql_user_id))
        
        conn.commit()
        cur.close()
        conn.close()
        
        return redirect(url_for('dashboard'))

    except Exception as e:
        return f"Rename failed: {str(e)}"
    

@app.route('/login')
def login():
    return render_template('login.html', firebase_conf=firebaseConfigData)


@app.route('/logout')
def logout():
    session.clear()
    
    return redirect(url_for('login'))

@app.route('/check_system')
def check_system():
    try:
        status_url = "https://europe-west2-cloudproject-478717.cloudfunctions.net/system_status"
        
        response = requests.get(status_url, timeout=2) # 2 second timeout
        
        if response.status_code == 200:
            return jsonify(response.json())
        else:
            return jsonify({"status": "error", "message": "Cloud function offline"}), 503
            
    except Exception as e:
        return jsonify({"status": "offline", "error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)