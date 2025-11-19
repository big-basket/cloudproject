from flask import Flask, render_template, request, redirect, url_for, flash

app = Flask(__name__)

# Required for 'get_flashed_messages' to work securely
app.secret_key = "change_this_to_a_random_secret_key"

# Route for the home page (redirects to login)
@app.route('/')
def home():
    return redirect(url_for('login'))

# Route for Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        # --- SIMPLE DUMMY LOGIC ---
        # In a real app, check against a database here.
        if username == "admin" and password == "password":
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid username or password!") # This triggers the alert in your HTML
            return redirect(url_for('login'))
            
    return render_template('login.html')

# Route for Dashboard
@app.route('/dashboard')
def dashboard():
    # Ensure you have some content in templates/dashboard.html
    return render_template('dashboard.html')

# Route for Register
@app.route('/register')
def register():
    # Ensure you have some content in templates/register.html
    return render_template('register.html')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
