from flask import Flask, render_template, request, redirect, url_for, flash, abort, jsonify, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_mail import Mail, Message
from models import *
from functools import wraps
from mongoengine import connect, Q
import uuid
import os
import json
import random
import string
from dotenv import load_dotenv

load_dotenv()

import re

from werkzeug.utils import secure_filename
from datetime import datetime, timedelta

app = Flask(__name__)
app.config['SECRET_KEY'] = 'supersecretkey123'

# --- Email Configuration (Real World) ---
app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', 'True') == 'True'
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', 'your-email@gmail.com')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD', 'your-app-password')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_DEFAULT_SENDER', 'your-email@gmail.com')

mail = Mail(app)

# --- Validation Helpers ---
def is_password_strong(password):
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one capital letter."
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", password):
        return False, "Password must contain at least one special symbol."
    return True, ""

# --- Captcha Helper ---
def generate_captcha():
    chars = string.ascii_uppercase + string.ascii_lowercase + string.digits
    captcha_text = ''.join(random.choices(chars, k=6))
    session['captcha_answer'] = captcha_text
    return captcha_text

def generate_otp():
    return ''.join(random.choices(string.digits, k=6))

def send_otp_email(email, otp):
    try:
        msg = Message('Your DBS Express Verification Code',
                      recipients=[email])
        msg.body = f"Hello,\n\nYour verification code for DBS Express is: {otp}\n\nThis code will expire in 10 minutes.\n\nThank you!"
        msg.html = render_template('email/otp_email.html', otp=otp)
        mail.send(msg)
        app.logger.info(f"REAL EMAIL SENT TO: {email} with OTP: {otp}")
        return True
    except Exception as e:
        app.logger.error(f"Error sending email: {e}")
        # Fallback to console for dev
        app.logger.info("\n" + "="*50)
        app.logger.info(f"MOCK EMAIL (FALLBACK) SENT TO: {email}")
        app.logger.info(f"YOUR OTP CODE IS: {otp}")
        app.logger.info("="*50 + "\n")
        return False

def send_ticket_email(booking):
    try:
        msg = Message(f'Ticket Confirmation - {booking.route.bus.name}',
                      recipients=[booking.user.email])
        msg.html = render_template('email/ticket_email.html', booking=booking)
        mail.send(msg)
        app.logger.info(f"REAL TICKET EMAIL SENT TO: {booking.user.email} for TXN: {booking.transaction_id}")
        return True
    except Exception as e:
        app.logger.error(f"Error sending ticket email: {e}")
        # Fallback to console for dev
        app.logger.info("\n" + "="*50)
        app.logger.info(f"MOCK TICKET EMAIL (FALLBACK) SENT TO: {booking.user.email}")
        app.logger.info(f"BOOKING DETAILS: {booking.route.bus.name}, Seats: {booking.seats}, TXN: {booking.transaction_id}")
        app.logger.info("="*50 + "\n")
        return False

app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
connect(db='travel_booking_db', host='localhost', port=27017)

login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return User.objects(id=user_id).first()

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

# --- Auth Routes ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.objects(email=email, role='user').first()
        if user and user.check_password(password):
            # Send OTP for login too
            otp = generate_otp()
            user.otp = otp
            user.otp_expiry = datetime.utcnow() + timedelta(minutes=10)
            user.save()
            send_otp_email(user.email, otp)
            session['pending_user_id'] = str(user.id)
            session['auth_action'] = 'login'
            return redirect(url_for('verify_otp'))
        flash('Invalid email or password', 'danger')
    return render_template('login.html')

@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user_captcha = request.form.get('captcha')
        
        if user_captcha != session.get('captcha_answer'):
            flash('Invalid Captcha. Please try again.', 'danger')
            return redirect(url_for('admin_login'))
            
        user = User.objects(email=email, role='admin').first()
        if user and user.check_password(password):
            otp = generate_otp()
            user.otp = otp
            user.otp_expiry = datetime.utcnow() + timedelta(minutes=10)
            user.save()
            send_otp_email(user.email, otp)
            session['pending_user_id'] = str(user.id)
            session['auth_action'] = 'login'
            session.pop('captcha_answer', None)
            return redirect(url_for('verify_otp'))
        flash('Invalid Admin credentials', 'danger')
    
    captcha_text = generate_captcha()
    return render_template('admin_login.html', captcha_text=captcha_text)

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password')
        
        is_strong, message = is_password_strong(password)
        if not is_strong:
            flash(message, 'danger')
            return redirect(url_for('signup'))
            
        if User.objects(username=username).first():
            flash('Username already exists', 'danger')
            return redirect(url_for('signup'))
        if User.objects(email=email).first():
            flash('Email already registered', 'danger')
            return redirect(url_for('signup'))
            
        # Store in session temporarily
        session['signup_data'] = {
            'username': username,
            'email': email,
            'phone_number': phone,
            'password': password,
            'role': 'user'
        }
        otp = generate_otp()
        session['otp'] = otp
        session['otp_expiry'] = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
        session['auth_action'] = 'signup'
        
        send_otp_email(email, otp)
        flash('OTP sent to your email. Please verify.', 'info')
        return redirect(url_for('verify_otp'))
        
    return render_template('signup.html')

@app.route('/admin-signup', methods=['GET', 'POST'])
def admin_signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password')
        user_captcha = request.form.get('captcha')
        
        if user_captcha != session.get('captcha_answer'):
            flash('Invalid Captcha. Please try again.', 'danger')
            return redirect(url_for('admin_signup'))
            
        is_strong, message = is_password_strong(password)
        if not is_strong:
            flash(f"Admin Security Error: {message}", 'danger')
            return redirect(url_for('admin_signup'))
            
        if User.objects(username=username).first():
            flash('Username already exists', 'danger')
            return redirect(url_for('admin_signup'))
        if User.objects(email=email).first():
            flash('Email already registered', 'danger')
            return redirect(url_for('admin_signup'))
            
        # Store in session temporarily
        session['signup_data'] = {
            'username': username,
            'email': email,
            'phone_number': phone,
            'password': password,
            'role': 'admin'
        }
        otp = generate_otp()
        session['otp'] = otp
        session['otp_expiry'] = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
        session['auth_action'] = 'signup'
        
        send_otp_email(email, otp)
        session.pop('captcha_answer', None)
        flash('Admin OTP sent to your email. Please verify.', 'info')
        return redirect(url_for('verify_otp'))
        
    captcha_text = generate_captcha()
    return render_template('admin_signup.html', captcha_text=captcha_text)

@app.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():
    if request.method == 'POST':
        user_otp = request.form.get('otp')
        action = session.get('auth_action')
        
        if action == 'signup':
            stored_otp = session.get('otp')
            expiry_str = session.get('otp_expiry')
            if stored_otp and expiry_str:
                expiry = datetime.fromisoformat(expiry_str)
                if datetime.utcnow() > expiry:
                    flash('OTP expired. Please signup again.', 'danger')
                    return redirect(url_for('signup'))
                
                if user_otp == stored_otp:
                    signup_data = session.get('signup_data')
                    new_user = User(
                        username=signup_data['username'], 
                        email=signup_data['email'], 
                        phone_number=signup_data.get('phone_number'),
                        role=signup_data['role']
                    )
                    new_user.set_password(signup_data['password'])
                    new_user.save()
                    
                    session.pop('signup_data', None)
                    session.pop('otp', None)
                    session.pop('otp_expiry', None)
                    session.pop('auth_action', None)
                    
                    flash('Account verified and created! Please login.', 'success')
                    return redirect(url_for('login') if signup_data['role'] == 'user' else url_for('admin_login'))
                else:
                    flash('Invalid OTP. Please try again.', 'danger')
            else:
                flash('Session expired. Please signup again.', 'danger')
                return redirect(url_for('signup'))
                
        elif action == 'login':
            user_id = session.get('pending_user_id')
            user = User.objects(id=user_id).first()
            if user and user.otp == user_otp:
                if datetime.utcnow() > user.otp_expiry:
                    flash('OTP expired. Please login again.', 'danger')
                    return redirect(url_for('login'))
                
                # Clear OTP
                user.otp = None
                user.otp_expiry = None
                user.save()
                
                login_user(user)
                session.pop('pending_user_id', None)
                session.pop('auth_action', None)
                
                if user.role == 'admin':
                    return redirect(url_for('admin_dashboard'))
                return redirect(url_for('home'))
            else:
                flash('Invalid OTP. Please try again.', 'danger')
                
    return render_template('verify_otp.html')

@app.route('/resend-otp')
def resend_otp():
    action = session.get('auth_action')
    
    if action == 'signup':
        signup_data = session.get('signup_data')
        if not signup_data:
            flash('Session expired. Please signup again.', 'danger')
            return redirect(url_for('signup'))
            
        otp = generate_otp()
        session['otp'] = otp
        session['otp_expiry'] = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
        send_otp_email(signup_data['email'], otp)
        flash('A new OTP has been sent to your email.', 'info')
        return redirect(url_for('verify_otp'))
        
    elif action == 'login':
        user_id = session.get('pending_user_id')
        if not user_id:
            flash('Session expired. Please login again.', 'danger')
            return redirect(url_for('login'))
            
        user = User.objects(id=user_id).first()
        if user:
            otp = generate_otp()
            user.otp = otp
            user.otp_expiry = datetime.utcnow() + timedelta(minutes=10)
            user.save()
            send_otp_email(user.email, otp)
            flash('A new OTP has been sent to your email.', 'info')
            return redirect(url_for('verify_otp'))
        else:
            flash('User not found. Please login again.', 'danger')
            return redirect(url_for('login'))
            
    flash('Invalid request.', 'danger')
    return redirect(url_for('home'))
    
@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        username = request.form.get('username')
        new_password = request.form.get('password')
        
        user = User.objects(username=username).first()
        if user:
            user.set_password(new_password)
            user.save()
            flash('Password reset successful! Please login with your new password.', 'success')
            if user.role == 'admin':
                return redirect(url_for('admin_login'))
            return redirect(url_for('login'))
        else:
            flash('Username not found.', 'danger')
            
    return render_template('forgot_password.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))


# --- Admin Routes ---
@app.route('/admin')
@admin_required
def admin_dashboard():
    buses_count = Bus.objects.count()
    routes_count = Route.objects.count()
    bookings_count = Booking.objects.count()
    parcels_count = Parcel.objects.count()
    
    # Calculate Total Revenue from Confirmed bookings
    confirmed_bookings = Booking.objects(status='Confirmed')
    total_revenue = sum(booking.total_price for booking in confirmed_bookings)
    
    return render_template('admin/dashboard.html', 
                         buses_count=buses_count, 
                         routes_count=routes_count, 
                         bookings_count=bookings_count,
                         parcels_count=parcels_count,
                         total_revenue=total_revenue)

@app.route('/admin/buses', methods=['GET', 'POST'])
@admin_required
def manage_buses():
    if request.method == 'POST':
        name = request.form.get('name')
        vehicle_number = request.form.get('vehicle_number', 'Unassigned')
        bus_type = request.form.get('type')
        total_seats = int(request.form.get('total_seats'))
        layout = request.form.get('layout', '2+2')
        bus = Bus(name=name, vehicle_number=vehicle_number, type=bus_type, total_seats=total_seats, layout=layout)
        bus.save()
        flash('Bus added successfully', 'success')
        return redirect(url_for('manage_buses'))
    buses = Bus.objects()
    return render_template('admin/manage_buses.html', buses=buses)

@app.route('/admin/buses/delete/<id>')
@admin_required
def delete_bus(id):
    bus = Bus.objects(id=id).first()
    if bus:
        bus.delete()
        flash('Bus deleted successfully', 'success')
    return redirect(url_for('manage_buses'))

@app.route('/admin/buses/edit/<id>', methods=['POST'])
@admin_required
def edit_bus(id):
    bus = Bus.objects(id=id).first()
    if bus:
        bus.name = request.form.get('name')
        bus.vehicle_number = request.form.get('vehicle_number', 'Unassigned')
        bus.type = request.form.get('type')
        bus.total_seats = int(request.form.get('total_seats'))
        bus.layout = request.form.get('layout', '2+2')
        bus.save()
        flash('Bus updated successfully', 'success')
    return redirect(url_for('manage_buses'))

@app.route('/admin/routes', methods=['GET', 'POST'])
@admin_required
def manage_routes():
    if request.method == 'POST':
        bus_id = request.form.get('bus_id')
        source = request.form.get('source')
        destination = request.form.get('destination')
        sub_stations = request.form.get('sub_stations', '')
        date = request.form.get('date')
        time = request.form.get('time', 'N/A')
        destination_time = request.form.get('destination_time', 'N/A')
        duration = request.form.get('duration', 'N/A')
        boarding_points = request.form.get('boarding_points', '')
        dropping_points = request.form.get('dropping_points', '')

        try:
            price = float(request.form.get('price', 0))
        except (ValueError, TypeError):
            flash('Invalid price format. Please enter a valid number.', 'danger')
            return redirect(url_for('manage_routes'))
            
        bus = Bus.objects(id=bus_id).first() if bus_id else None
        if not bus:
            flash('Please select a valid bus operator.', 'warning')
            return redirect(url_for('manage_routes'))

        route = Route(bus=bus, source=source, destination=destination, sub_stations=sub_stations, 
                      date=date, time=time, destination_time=destination_time, duration=duration, price=price,
                      boarding_points=boarding_points, dropping_points=dropping_points)
        route.save()
        flash('Route added successfully', 'success')
        return redirect(url_for('manage_routes'))
        
    routes = Route.objects()
    buses = Bus.objects()
    destination = request.args.get('destination', '')
    return render_template('admin/manage_routes.html', routes=routes, buses=buses, destination=destination)

@app.route('/admin/routes/edit/<id>', methods=['POST'])
@admin_required
def edit_route(id):
    route = Route.objects(id=id).first()
    if route:
        try:
            route.price = float(request.form.get('price', 0))
        except (ValueError, TypeError):
            flash('Invalid price format.', 'danger')
            return redirect(url_for('manage_routes'))

        route.bus = Bus.objects(id=request.form.get('bus_id')).first()
        route.source = request.form.get('source')
        route.destination = request.form.get('destination')
        route.sub_stations = request.form.get('sub_stations', '')
        route.date = request.form.get('date')
        route.time = request.form.get('time', 'N/A')
        route.destination_time = request.form.get('destination_time', 'N/A')
        route.duration = request.form.get('duration', 'N/A')
        route.boarding_points = request.form.get('boarding_points', '')
        route.dropping_points = request.form.get('dropping_points', '')
        route.save()
        flash('Route updated successfully', 'success')
    return redirect(url_for('manage_routes'))

@app.route('/admin/routes/delete/<id>')
@admin_required
def delete_route(id):
    route = Route.objects(id=id).first()
    if route:
        route.delete()
        flash('Route deleted successfully', 'success')
    return redirect(url_for('manage_routes'))

@app.route('/admin/bookings')
@admin_required
def view_all_bookings():
    bookings = Booking.objects()
    return render_template('admin/bookings.html', bookings=bookings)

@app.route('/admin/ticket-scanner')
@admin_required
def ticket_scanner():
    return render_template('admin/ticket_scanner.html')

@app.route('/admin/api/verify-ticket/<ticket_id>')
@admin_required
def api_verify_ticket(ticket_id):
    booking = Booking.objects(transaction_id=ticket_id).first()
    if not booking:
        # Try finding by MongoDB ID
        try:
            booking = Booking.objects(id=ticket_id).first()
        except:
            pass
            
    if booking:
        return {
            'success': True,
            'name': booking.user.username,
            'bus': booking.route.bus.name,
            'seats': booking.seats,
            'date': booking.route.date,
            'time': booking.route.time,
            'amount': booking.total_price,
            'status': booking.status,
            'from': booking.boarding_point or booking.route.source,
            'to': booking.dropping_point or booking.route.destination
        }
    return {'success': False, 'message': 'Ticket not found'}


@app.route('/admin/payment-settings', methods=['GET', 'POST'])
@admin_required
def payment_settings():
    settings = PaymentSettings.objects().first()
    if not settings:
        settings = PaymentSettings()
        settings.save()
        
    if request.method == 'POST':
        settings.upi_id = request.form.get('upi_id', 'admin@upi')
        settings.save()

        flash('Payment settings updated successfully', 'success')
        return redirect(url_for('payment_settings'))
        
    return render_template('admin/payment_settings.html', settings=settings)

@app.route('/admin/destinations', methods=['GET', 'POST'])
@admin_required
def manage_destinations():
    if request.method == 'POST':
        name = request.form.get('name')
        places = request.form.get('places')
        speciality = request.form.get('speciality')
        duration = request.form.get('duration', '1 Day')
        inclusions = request.form.get('inclusions', 'AC Bus, Tour Guide')
        description = request.form.get('description', '')
        try:
            package_price = float(request.form.get('package_price', 0))
        except (ValueError, TypeError):
            flash('Invalid package price format.', 'danger')
            return redirect(url_for('manage_destinations'))

        bus_id = request.form.get('bus_id')
        image_url = ""
        if 'image' in request.files:
            file = request.files['image']
            if file.filename != '':
                filename = secure_filename(file.filename)
                filename = f"{uuid.uuid4().hex[:8]}_{filename}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                image_url = url_for('static', filename=f'uploads/{filename}')
        
        if not image_url:
            flash('Please upload an image for the destination.', 'warning')
            return redirect(url_for('manage_destinations'))

        bus = Bus.objects(id=bus_id).first() if bus_id else None
        dest = PopularDestination(name=name, places=places, speciality=speciality, duration=duration, inclusions=inclusions, description=description, package_price=package_price, image_url=image_url, linked_bus=bus)
        dest.save()
        flash('Destination added successfully', 'success')
        
        if request.form.get('action') == 'add_and_route':
            return redirect(url_for('manage_routes', destination=name))
            
        return redirect(url_for('manage_destinations'))
        
    destinations = PopularDestination.objects()
    buses = Bus.objects()
    return render_template('admin/manage_destinations.html', destinations=destinations, buses=buses)

@app.route('/admin/destinations/edit/<id>', methods=['POST'])
@admin_required
def edit_destination(id):
    dest = PopularDestination.objects(id=id).first()
    if dest:
        dest.name = request.form.get('name')
        dest.places = request.form.get('places')
        dest.speciality = request.form.get('speciality')
        dest.duration = request.form.get('duration', '1 Day')
        dest.inclusions = request.form.get('inclusions', 'AC Bus, Tour Guide')
        dest.description = request.form.get('description', '')
        dest.package_price = float(request.form.get('package_price'))
        bus_id = request.form.get('bus_id')
        dest.linked_bus = Bus.objects(id=bus_id).first() if bus_id else None
        
        if 'image' in request.files:
            file = request.files['image']
            if file.filename != '':
                filename = secure_filename(file.filename)
                filename = f"{uuid.uuid4().hex[:8]}_{filename}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                dest.image_url = url_for('static', filename=f'uploads/{filename}')
                
        dest.save()
        flash('Destination updated successfully', 'success')
    return redirect(url_for('manage_destinations'))

@app.route('/admin/destinations/delete/<id>')
@admin_required
def delete_destination(id):
    dest = PopularDestination.objects(id=id).first()
    if dest:
        dest.delete()
        flash('Destination deleted successfully', 'success')
    return redirect(url_for('manage_destinations'))

@app.route('/admin/contacts')
@admin_required
def manage_contacts():
    messages = ContactMessage.objects().order_by('-created_at')
    return render_template('admin/manage_contacts.html', messages=messages)

@app.route('/admin/reply-contact/<id>', methods=['POST'])
@admin_required
def reply_contact_message(id):
    msg_obj = ContactMessage.objects(id=id).first()
    if not msg_obj:
        flash('Message not found.', 'danger')
        return redirect(url_for('manage_contacts'))
        
    reply_body = request.form.get('reply_message')
    if not reply_body:
        flash('Reply message cannot be empty.', 'warning')
        return redirect(url_for('manage_contacts'))
        
    try:
        reply = Message(
            subject=f"Re: {msg_obj.subject}",
            recipients=[msg_obj.email],
            body=f"Hello {msg_obj.name},\n\n{reply_body}\n\n---\nRegards,\nDBS Express Support Team"
        )
        mail.send(reply)
        flash(f'Successfully replied to {msg_obj.name}!', 'success')
    except Exception as e:
        app.logger.error(f"Failed to send reply to {msg_obj.email}: {e}")
        flash('Error sending email. Please check your SMTP settings.', 'danger')
        
    return redirect(url_for('manage_contacts'))

@app.route('/admin/contacts/delete/<id>')
@admin_required
def delete_contact(id):
    msg = ContactMessage.objects(id=id).first()
    if msg:
        msg.delete()
        flash('Message deleted successfully', 'success')
    return redirect(url_for('manage_contacts'))

# --- User Routes ---
@app.route('/')
def home():
    return render_template('user/index.html')

@app.route('/destinations')
def destinations():
    destinations_list = PopularDestination.objects()
    return render_template('user/destinations.html', destinations=destinations_list)

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        subject = request.form.get('subject')
        message = request.form.get('message')
        
        new_msg = ContactMessage(name=name, email=email, subject=subject, message=message)
        new_msg.save()
        flash('Your message has been sent! We will get back to you soon.', 'success')
        return redirect(url_for('contact'))
    return render_template('user/contact.html')

@app.route('/search')
def search():
    source = request.args.get('source')
    destination = request.args.get('destination')
    date = request.args.get('date')
    
    query = Route.objects
    if source:
        query = query.filter(Q(source__icontains=source) | Q(sub_stations__icontains=source))
    if destination:
        query = query.filter(Q(destination__icontains=destination) | Q(sub_stations__icontains=destination))
    if date:
        query = query.filter(date=date)
        
    routes = query.all()
    return render_template('user/search_results.html', routes=routes, source=source, destination=destination, date=date)

@app.route('/book/<route_id>')
@login_required
def book_seat(route_id):
    route = Route.objects(id=route_id).first()
    if not route:
        abort(404)
        
    valid_time = datetime.utcnow() - timedelta(minutes=15)
    bookings = Booking.objects(Q(route=route) & (Q(status='Confirmed') | (Q(status='Pending') & Q(created_at__gte=valid_time))))
    booked_seats = []
    for b in bookings:
        booked_seats.extend(b.seat_list)
        
    boarding_point = request.args.get('boarding_point', route.source)
    dropping_point = request.args.get('destination', route.destination)
        
    return render_template('user/seat_selection.html', route=route, booked_seats=booked_seats, initial_boarding_point=boarding_point, dropping_point=dropping_point)

@app.route('/payment/<route_id>', methods=['POST'])
@login_required
def payment(route_id):
    route = Route.objects(id=route_id).first()
    if not route:
        abort(404)
        
    seats_str = request.form.get('selected_seats')
    boarding_point = request.form.get('boarding_point')
    dropping_point = request.form.get('dropping_point', route.destination)
    if not seats_str:
        flash('No seats selected', 'danger')
        return redirect(url_for('book_seat', route_id=route_id))
        
    # Validate availability again
    valid_time = datetime.utcnow() - timedelta(minutes=15)
    existing_bookings = Booking.objects(Q(route=route) & (Q(status='Confirmed') | (Q(status='Pending') & Q(created_at__gte=valid_time))))
    booked_seats = []
    for b in existing_bookings:
        booked_seats.extend(b.seat_list)
        
    requested_seats = [s.strip() for s in seats_str.split(',') if s.strip()]
    for s in requested_seats:
        if s in booked_seats:
            flash('One or more selected seats were just booked or blocked. Please select again.', 'danger')
            return redirect(url_for('book_seat', route_id=route_id))
            
    price_per_seat = route.get_price_for_boarding(boarding_point)
    total_price = len(requested_seats) * price_per_seat
    
    # Create Pending Booking
    booking = Booking(
        user=current_user._get_current_object(),
        route=route,
        seats=seats_str,
        total_price=total_price,
        boarding_point=boarding_point,
        dropping_point=dropping_point,
        status='Pending'
    )
    booking.save()
    
    settings = PaymentSettings.objects().first()
    if not settings:
        settings = PaymentSettings()
        settings.save()

    return render_template('user/payment.html', route=route, booking=booking, seats_str=seats_str,
                           total_price=total_price, boarding_point=boarding_point,
                           dropping_point=dropping_point, settings=settings)


@app.route('/checkout/<booking_id>', methods=['POST'])
@login_required
def checkout(booking_id):
    booking = Booking.objects(id=booking_id).first()
    if not booking:
        abort(404)
        
    if str(booking.user.id) != str(current_user.id):
        abort(403)
        
    payment_status = request.form.get('payment_status', 'Confirmed')
    payment_method = request.form.get('payment_method', 'Unknown')
    manual_txn_id = request.form.get('transaction_id', '').strip()
    
    booking.status = payment_status
    booking.payment_method = payment_method
    
    if manual_txn_id:
        booking.transaction_id = manual_txn_id
    elif not booking.transaction_id:
        booking.transaction_id = 'TXN' + uuid.uuid4().hex[:10].upper()
        
    booking.save()
    
    if payment_status == 'Confirmed':
        send_ticket_email(booking)
        flash(f'Payment successful! Ticket booked. Confirmation sent to {booking.user.email}. (TXN: {booking.transaction_id})', 'success')
    else:
        flash('Payment failed. Your blocked seats have been released.', 'danger')
        
    return redirect(url_for('my_bookings'))




@app.route('/cancel-booking/<booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    booking = Booking.objects(id=booking_id).first()
    if not booking or str(booking.user.id) != str(current_user.id):
        abort(403)
        
    booking.status = 'Cancelled'
    booking.save()
    flash('Booking cancelled successfully.', 'success')
    return redirect(url_for('my_bookings'))

@app.route('/my-bookings')
@login_required
def my_bookings():
    bookings = Booking.objects(user=current_user.id).order_by('-id')
    return render_template('user/my_bookings.html', bookings=bookings)

import random
import string

def generate_tracking_id():
    while True:
        tid = 'DBS' + ''.join(random.choices(string.digits, k=8))
        if not Parcel.objects(tracking_id=tid).first():
            return tid

# --- Parcel Routes ---
@app.route('/parcels', methods=['GET', 'POST'])
@login_required
def parcels():
    if request.method == 'POST':
        sender_name = request.form.get('sender_name')
        sender_phone = request.form.get('sender_phone')
        receiver_name = request.form.get('receiver_name')
        receiver_phone = request.form.get('receiver_phone')
        route_id = request.form.get('route_id')
        
        route = Route.objects(id=route_id).first() if route_id else None
        if not route:
            flash('Invalid or unavailable bus route selected.', 'danger')
            return redirect(url_for('parcels'))
            
        pickup_address = route.source
        delivery_address = route.destination
        parcel_weight = request.form.get('parcel_weight')
        parcel_description = request.form.get('parcel_description')
        service_type = request.form.get('service_type', 'Standard')
        
        tracking_id = generate_tracking_id()
        
        # Calculate Price
        try:
            # Extract numeric weight if possible, else default to 1kg
            weight_val = float(re.findall(r"[-+]?\d*\.\d+|\d+", parcel_weight)[0]) if parcel_weight else 1.0
        except:
            weight_val = 1.0
            
        base_price = 50.0
        per_kg_rate = 20.0
        multiplier = 1.0
        if service_type == 'Express': multiplier = 1.5
        elif service_type == 'Priority': multiplier = 2.0
        
        total_price = (base_price + (weight_val * per_kg_rate)) * multiplier
        
        parcel = Parcel(
            user=current_user._get_current_object(),
            route=route,
            tracking_id=tracking_id,
            sender_name=sender_name,
            sender_phone=sender_phone,
            receiver_name=receiver_name,
            receiver_phone=receiver_phone,
            pickup_address=pickup_address,
            delivery_address=delivery_address,
            parcel_weight=parcel_weight,
            parcel_description=parcel_description,
            service_type=service_type,
            total_price=total_price,
            payment_status='Pending',
            history=[{
                'status': 'Pending',
                'message': 'Parcel booking request received. Awaiting payment.',
                'timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }]
        )
        parcel.save()
        return redirect(url_for('parcel_payment', parcel_id=parcel.id))
        
    user_parcels = Parcel.objects(user=current_user.id).order_by('-created_at')
    routes = Route.objects()
    return render_template('user/parcels.html', parcels=user_parcels, routes=routes)

@app.route('/parcel-payment/<parcel_id>')
@login_required
def parcel_payment(parcel_id):
    parcel = Parcel.objects(id=parcel_id).first()
    if not parcel or str(parcel.user.id) != str(current_user.id):
        abort(404)
        
    settings = PaymentSettings.objects().first()
    if not settings:
        settings = PaymentSettings()
        settings.save()
        
    return render_template('user/parcel_payment.html', parcel=parcel, settings=settings)

@app.route('/parcel-checkout/<parcel_id>', methods=['POST'])
@login_required
def parcel_checkout(parcel_id):
    parcel = Parcel.objects(id=parcel_id).first()
    if not parcel or str(parcel.user.id) != str(current_user.id):
        abort(404)
        
    payment_status = request.form.get('payment_status', 'Paid')
    payment_method = request.form.get('payment_method', 'UPI')
    manual_txn_id = request.form.get('transaction_id', '').strip()
    
    parcel.payment_status = 'Paid' if payment_status == 'Confirmed' else 'Failed'
    parcel.payment_method = payment_method
    
    if manual_txn_id:
        parcel.transaction_id = manual_txn_id
    else:
        parcel.transaction_id = 'TID' + uuid.uuid4().hex[:10].upper()
        
    if parcel.payment_status == 'Paid':
        parcel.history.append({
            'status': 'Paid',
            'message': f'Payment of ₹{parcel.total_price} received via {payment_method}.',
            'timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        })
        flash('Payment successful! Your parcel booking is confirmed.', 'success')
    else:
        flash('Payment failed. Please try again from the dashboard.', 'danger')
        
    parcel.save()
    return redirect(url_for('parcels'))

@app.route('/track', methods=['GET', 'POST'])
def track_parcel():
    tracking_id = request.args.get('tracking_id') or request.form.get('tracking_id')
    parcel = None
    if tracking_id:
        parcel = Parcel.objects(tracking_id=tracking_id).first()
        if not parcel:
            flash('Invalid Tracking ID.', 'danger')
            
    return render_template('user/track.html', parcel=parcel, tracking_id=tracking_id)

@app.route('/cancel-parcel/<id>', methods=['POST'])
@login_required
def cancel_parcel(id):
    parcel = Parcel.objects(id=id, user=current_user.id).first()
    if parcel and parcel.status == 'Pending':
        parcel.status = 'Cancelled'
        parcel.history.append({
            'status': 'Cancelled',
            'message': 'Booking cancelled by user.',
            'timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        })
        parcel.save()
        flash('Parcel booking cancelled.', 'info')
    else:
        flash('Cannot cancel this parcel.', 'danger')
    return redirect(url_for('parcels'))

@app.route('/admin/parcels')
@admin_required
def manage_parcels():
    all_parcels = Parcel.objects().order_by('-created_at')
    return render_template('admin/manage_parcels.html', parcels=all_parcels)

@app.route('/admin/parcels/update-status/<id>', methods=['POST'])
@admin_required
def update_parcel_status(id):
    parcel = Parcel.objects(id=id).first()
    if parcel:
        new_status = request.form.get('status')
        message = request.form.get('message', f'Status updated to {new_status}')
        
        parcel.status = new_status
        parcel.history.append({
            'status': new_status,
            'message': message,
            'timestamp': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        })
        parcel.save()
        flash(f'Parcel status updated: {new_status}', 'success')
    return redirect(url_for('manage_parcels'))


@app.route('/admin/parcels/delete/<id>')
@admin_required
def delete_parcel(id):
    parcel = Parcel.objects(id=id).first()
    if parcel:
        parcel.delete()
        flash('Parcel record deleted.', 'success')
    return redirect(url_for('manage_parcels'))


@app.route('/api/locations')
def get_locations():
    locations = set()
    routes = Route.objects.only('source', 'destination', 'sub_stations').all()
    for route in routes:
        if route.source: locations.add(route.source.strip())
        if route.destination: locations.add(route.destination.strip())
        if route.sub_stations:
            for s in route.sub_stations.split(','):
                s = s.strip()
                if not s: continue
                name = s.split(':')[0].strip()
                if name: locations.add(name)
    
    # Also add popular destinations
    dests = PopularDestination.objects.only('name').all()
    for d in dests:
        if d.name: locations.add(d.name.strip())
        
    return jsonify(sorted(list(locations)))


# --- DB Initialization ---
def init_db():
    if not User.objects(username='admin').first():
        admin = User(username='admin', email='admin@example.com', role='admin')
        admin.set_password('admin123')
        admin.save()

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
