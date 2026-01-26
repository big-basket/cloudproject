import os
from flask import Flask, render_template, request, redirect, url_for, flash
import psycopg2
import firebase_admin
from firebase_admin import credentials, auth

app = Flask(__name__)

app.secret_key = "change_this_to_a_random_secret_key"
DB_URL = os.environ.get("NEONDB_URL")


# Route for the home page (redirects to login)
@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/add_note', methods=['POST'])
def add_note():
    pass

# Route for Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        if username == "admin" and password == "password":
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid username or password!") 
            return redirect(url_for('login'))
            
    return render_template('login.html')

# Route for Dashboard
@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

# Route for Register
@app.route('/register')
def register():
    return render_template('register.html')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
