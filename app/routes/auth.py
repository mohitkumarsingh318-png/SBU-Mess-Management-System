from datetime import datetime, timedelta
import hashlib
import hmac
import re
import secrets
from smtplib import SMTPException

from flask import Blueprint, current_app, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from app import db, mail
from app.models import EmailVerification, PasswordReset, User
from flask_mail import Message
from functools import wraps

auth_bp = Blueprint('auth', __name__)


def _new_verification_code():
    return f'{secrets.randbelow(1_000_000):06d}'


def _code_hash(code):
    return hashlib.sha256(code.encode('utf-8')).hexdigest()


def _send_password_reset_email(email, token):
    reset_url = url_for('auth.reset_password', token=token, _external=True)
    message = Message(
        subject='Reset your Mess Management password',
        recipients=[email],
        body=(
            'A password reset was requested for your Mess Management account.\n\n'
            f'Reset your password using this link:\n{reset_url}\n\n'
            'This link expires in 30 minutes. If you did not request this, you can ignore this email.'
        ),
    )
    mail.send(message)


def _prepare_email_verification(user, email):
    code = _new_verification_code()
    verification = EmailVerification.query.filter_by(user_id=user.id).first()
    if verification is None:
        verification = EmailVerification(user_id=user.id)
        db.session.add(verification)
    verification.email = email
    verification.code_hash = _code_hash(code)
    verification.expires_at = datetime.utcnow() + timedelta(minutes=10)
    verification.is_verified = False
    verification.attempt_count = 0
    return code


def _prepare_password_reset(user):
    token = secrets.token_urlsafe(32)
    reset = PasswordReset.query.filter_by(user_id=user.id).first()
    if reset is None:
        reset = PasswordReset(user_id=user.id)
        db.session.add(reset)
    reset.token_hash = _code_hash(token)
    reset.expires_at = datetime.utcnow() + timedelta(minutes=30)
    return token


def _send_verification_email(email, code):
    message = Message(
        subject='Your Mess Management verification code',
        recipients=[email],
        body=(
            f'Your email verification code is {code}.\n\n'
            'Enter this six-digit code in the Mess Management app within 10 minutes. '
            'If you did not request this, you can ignore this email.'
        ),
    )
    mail.send(message)


def role_required(role):
    """Decorator to check if user has required role"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('auth.login'))
            if current_user.role != role:
                flash('You do not have permission to access this page.', 'danger')
                return redirect(url_for('auth.login'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@auth_bp.route('/')
def index():
    """Home page - redirect based on user role"""
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin.dashboard'))
        elif current_user.role == 'staff':
            return redirect(url_for('staff.dashboard'))
        else:
            return redirect(url_for('student.dashboard'))
    return render_template('index.html')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Log in an admin, staff member, or student."""
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin.dashboard'))
        elif current_user.role == 'staff':
            return redirect(url_for('staff.dashboard'))
        else:
            logout_user()
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password')
        selected_role = request.form.get('role', '').strip()
        if selected_role not in ('admin', 'staff', 'student'):
            flash('Choose Admin, Staff, or Student to log in.', 'danger')
            return render_template('auth/login.html', selected_role='')
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            if not user.is_active:
                flash('Your account has been deactivated. Please contact admin.', 'danger')
                return redirect(url_for('auth.login'))
            verification = EmailVerification.query.filter_by(user_id=user.id).first()
            if verification and (
                verification.email != user.email or not verification.is_verified
            ):
                flash('Please verify your email address before logging in.', 'warning')
                return redirect(url_for('auth.login'))
            if user.role not in ('admin', 'staff', 'student'):
                flash('This account does not have a supported login role.', 'danger')
                return redirect(url_for('auth.login'))
            if selected_role != user.role:
                flash(f'This account is registered as {user.role.title()}. Select the correct account type and try again.', 'danger')
                return render_template('auth/login.html', selected_role=selected_role)
            
            login_user(user)
            flash(f'Welcome back, {user.full_name}!', 'success')
            
            # Redirect based on role
            if user.role == 'admin':
                return redirect(url_for('admin.dashboard'))
            elif user.role == 'staff':
                return redirect(url_for('staff.dashboard'))
            else:
                return redirect(url_for('student.dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
    
    return render_template('auth/login.html', selected_role='')


@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Email a time-limited password reset link without revealing account existence."""
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        user = User.query.filter_by(email=email, is_active=True).first()
        verification = (
            EmailVerification.query.filter_by(user_id=user.id).first()
            if user else None
        )
        if user and (
            verification is None
            or (verification.email == user.email and verification.is_verified)
        ):
            token = _prepare_password_reset(user)
            db.session.commit()
            try:
                _send_password_reset_email(email, token)
            except (SMTPException, OSError):
                current_app.logger.exception('Could not send password reset email')
                flash(
                    'The reset email could not be sent. Check the Gmail settings and try again.',
                    'danger',
                )
                return redirect(url_for('auth.forgot_password'))

        flash(
            'If an active account uses that verified email, a password reset link has been sent.',
            'info',
        )
        return redirect(url_for('auth.login'))

    return render_template('auth/forgot_password.html')


@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Set a new password using a valid, single-use reset token."""
    token_digest = _code_hash(token)
    reset = PasswordReset.query.filter_by(token_hash=token_digest).first()
    if not reset or not hmac.compare_digest(reset.token_hash, token_digest):
        flash('This password reset link is invalid or has already been used.', 'danger')
        return redirect(url_for('auth.forgot_password'))
    if reset.expires_at <= datetime.utcnow():
        db.session.delete(reset)
        db.session.commit()
        flash('This password reset link has expired. Request a new one.', 'warning')
        return redirect(url_for('auth.forgot_password'))

    user = db.session.get(User, reset.user_id)
    if not user or not user.is_active:
        db.session.delete(reset)
        db.session.commit()
        flash('This password reset link is no longer valid.', 'danger')
        return redirect(url_for('auth.forgot_password'))

    if request.method == 'POST':
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        if len(password) < 6:
            flash('Password must be at least 6 characters long.', 'danger')
        elif password != confirm_password:
            flash('Passwords do not match.', 'danger')
        else:
            user.set_password(password)
            db.session.delete(reset)
            db.session.commit()
            flash('Your password has been reset. You can now log in.', 'success')
            return redirect(url_for('auth.login'))

    return render_template('auth/reset_password.html', token=token)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """Student registration"""
    if current_user.is_authenticated:
        return redirect(url_for('auth.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        full_name = request.form.get('full_name')
        roll_number = request.form.get('roll_number')
        phone = request.form.get('phone')
        
        # Validation
        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('auth.register'))
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('auth.register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return redirect(url_for('auth.register'))
        
        if User.query.filter_by(roll_number=roll_number).first():
            flash('Roll number already registered.', 'danger')
            return redirect(url_for('auth.register'))
        
        # Create new user
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            roll_number=roll_number,
            phone=phone,
            role='student'
        )
        user.set_password(password)
        
        db.session.add(user)
        db.session.flush()
        code = _prepare_email_verification(user, email)
        db.session.commit()
        try:
            _send_verification_email(email, code)
        except (SMTPException, OSError):
            current_app.logger.exception('Could not send email verification to %s', email)
            flash(
                'Your account was created, but the verification email could not be sent. '
                'Check the Gmail settings and request another code.',
                'warning',
            )
        else:
            flash('Check your email for the six-digit code to verify your account.', 'success')
        return redirect(url_for('auth.verify_email', email=email))
    
    return render_template('auth/register.html')


@auth_bp.route('/verify-email', methods=['GET', 'POST'])
def verify_email():
    """Verify an account email using its emailed six-digit code."""
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        code = request.form.get('code', '').strip()
        user = User.query.filter_by(email=email).first()
        verification = (
            EmailVerification.query.filter_by(user_id=user.id).first()
            if user else None
        )
        if (
            not re.fullmatch(r'\d{6}', code)
            or not user
            or not verification
            or verification.email != email
            or verification.is_verified
            or verification.attempt_count >= 5
            or verification.expires_at <= datetime.utcnow()
        ):
            flash('The code is invalid or expired. Request a new code and try again.', 'danger')
            return redirect(url_for('auth.verify_email', email=email))

        if not hmac.compare_digest(verification.code_hash, _code_hash(code)):
            verification.attempt_count += 1
            db.session.commit()
            flash('The code is invalid or expired. Request a new code and try again.', 'danger')
            return redirect(url_for('auth.verify_email', email=email))

        verification.is_verified = True
        db.session.commit()
        flash('Email verified. You can now log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/verify_email.html', email=request.args.get('email', ''))


@auth_bp.route('/verify-email/resend', methods=['POST'])
def resend_verification_code():
    """Resend a verification code without disclosing account existence."""
    email = request.form.get('email', '').strip()
    user = User.query.filter_by(email=email).first()
    verification = (
        EmailVerification.query.filter_by(user_id=user.id).first()
        if user else None
    )
    if user and verification and not verification.is_verified:
        code = _prepare_email_verification(user, email)
        db.session.commit()
        try:
            _send_verification_email(email, code)
        except (SMTPException, OSError):
            current_app.logger.exception(
                'Could not resend email verification to %s', email
            )
            flash('The verification code could not be sent. Check the Gmail settings and try again.', 'danger')
            return redirect(url_for('auth.verify_email', email=email))

    flash('If that address has an unverified account, a new verification code has been sent.', 'info')
    return redirect(url_for('auth.verify_email', email=email))

@auth_bp.route('/logout')
@login_required
def logout():
    """User logout"""
    logout_user()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('auth.login'))

@auth_bp.route('/profile')
@login_required
def profile():
    """User profile page"""
    return render_template('auth/profile.html')

@auth_bp.route('/profile/update', methods=['POST'])
@login_required
def update_profile():
    """Update user profile"""
    full_name = request.form.get('full_name', '').strip()
    phone = request.form.get('phone', '').strip()
    email = request.form.get('email', '').strip()
    if not full_name or not email:
        flash('Full name and email are required.', 'danger')
        return redirect(url_for('auth.profile'))
    
    # Check if email is already taken by another user
    existing_user = User.query.filter_by(email=email).first()
    if existing_user and existing_user.id != current_user.id:
        flash('Email already in use by another account.', 'danger')
        return redirect(url_for('auth.profile'))
    
    current_user.full_name = full_name
    current_user.phone = phone
    email_changed = email != current_user.email
    current_user.email = email
    if email_changed:
        code = _prepare_email_verification(current_user, email)
        reset = PasswordReset.query.filter_by(user_id=current_user.id).first()
        if reset:
            db.session.delete(reset)
    db.session.commit()
    if email_changed:
        try:
            _send_verification_email(email, code)
        except (SMTPException, OSError):
            current_app.logger.exception('Could not send email verification to %s', email)
            flash(
                'Profile updated, but the new email could not be verified because '
                'the verification email could not be sent. Request another code.',
                'warning',
            )
        else:
            flash('Profile updated. Verify your new email address before your next login.', 'success')
    else:
        flash('Profile updated successfully!', 'success')
    return redirect(url_for('auth.profile'))

@auth_bp.route('/change-password', methods=['POST'])
@login_required
def change_password():
    """Change user password"""
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if not current_user.check_password(current_password):
        flash('Current password is incorrect.', 'danger')
        return redirect(url_for('auth.profile'))
    
    if new_password != confirm_password:
        flash('New passwords do not match.', 'danger')
        return redirect(url_for('auth.profile'))
    
    if len(new_password) < 6:
        flash('Password must be at least 6 characters long.', 'danger')
        return redirect(url_for('auth.profile'))
    
    current_user.set_password(new_password)
    reset = PasswordReset.query.filter_by(user_id=current_user.id).first()
    if reset:
        db.session.delete(reset)
    db.session.commit()
    
    flash('Password changed successfully!', 'success')
    return redirect(url_for('auth.profile'))
