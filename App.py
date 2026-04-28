import os
import uuid
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, jsonify
from werkzeug.utils import secure_filename
from flask_login import LoginManager, UserMixin, login_required, login_user, logout_user
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import pytz

# ==================== CONFIGURATION ====================
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-super-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ==================== INIT EXTENSIONS ====================
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# ==================== DATABASE MODELS ====================
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)

class Resource(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    type = db.Column(db.String(20), nullable=False)  # 'note' or 'pastpaper'
    filename = db.Column(db.String(200), nullable=False)
    original_filename = db.Column(db.String(200), nullable=False)
    upload_date = db.Column(db.DateTime, default=lambda: datetime.now(pytz.UTC))
    downloads = db.Column(db.Integer, default=0)

# ==================== AUTH SETUP ====================
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Create default admin if not exists
with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', password='admin123')  # Change password!
        db.session.add(admin)
        db.session.commit()

# ==================== ROUTES ====================
@app.route('/')
def index():
    """Main page with Matrix rain background and resources"""
    notes = Resource.query.filter_by(type='note').order_by(Resource.upload_date.desc()).all()
    pastpapers = Resource.query.filter_by(type='pastpaper').order_by(Resource.upload_date.desc()).all()
    return render_template('index.html', notes=notes, pastpapers=pastpapers)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username, password=password).first()
        if user:
            login_user(user)
            return redirect(url_for('admin_dashboard'))
        else:
            return render_template('login.html', error="Invalid credentials")
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/admin')
@login_required
def admin_dashboard():
    """Admin dashboard for uploading resources"""
    resources = Resource.query.order_by(Resource.upload_date.desc()).all()
    return render_template('admin.html', resources=resources)

@app.route('/upload', methods=['POST'])
@login_required
def upload_file():
    """Handle file uploads from admin"""
    if 'file' not in request.files:
        return redirect(url_for('admin_dashboard'))
    
    file = request.files['file']
    if file.filename == '':
        return redirect(url_for('admin_dashboard'))
    
    title = request.form.get('title', '')
    description = request.form.get('description', '')
    resource_type = request.form.get('type', 'note')
    
    if file:
        original_filename = secure_filename(file.filename)
        # Generate unique filename to avoid collisions
        unique_filename = f"{uuid.uuid4().hex}_{original_filename}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
        
        resource = Resource(
            title=title,
            description=description,
            type=resource_type,
            filename=unique_filename,
            original_filename=original_filename
        )
        db.session.add(resource)
        db.session.commit()
    
    return redirect(url_for('admin_dashboard'))

@app.route('/delete/<int:id>')
@login_required
def delete_resource(id):
    resource = Resource.query.get_or_404(id)
    # Delete the physical file
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], resource.filename)
    if os.path.exists(file_path):
        os.remove(file_path)
    db.session.delete(resource)
    db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/download/<int:id>')
def download_file(id):
    resource = Resource.query.get_or_404(id)
    resource.downloads += 1
    db.session.commit()
    return send_from_directory(
        app.config['UPLOAD_FOLDER'], 
        resource.filename, 
        as_attachment=True,
        download_name=resource.original_filename
    )

@app.route('/statistics')
def statistics():
    """API endpoint for resource statistics"""
    total_notes = Resource.query.filter_by(type='note').count()
    total_papers = Resource.query.filter_by(type='pastpaper').count()
    total_downloads = db.session.query(db.func.sum(Resource.downloads)).scalar() or 0
    
    return jsonify({
        'notes': total_notes,
        'pastpapers': total_papers,
        'downloads': total_downloads
    })

# ==================== MAIN ====================
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)