import logging

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Response,
    Depends,
    BackgroundTasks
)

from pydantic import BaseModel, EmailStr, SecretStr, Field
from database import get_db
from security import hash_password, verify_password
from otp_service import generate_otp, verify_otp
from auth_rate_limit import allow_request

from password_reset_service import (
    generate_reset_code,
    reset_password
)

from email_service import (
    send_password_reset_email,
    send_password_changed_email,
    send_verification_email,
    send_registration_email,
    send_login_email
)

from sessions import (
    COOKIE_NAME,
    SESSION_DURATION,
    SECURE_COOKIE,
    create_session,
    get_current_user,
    delete_session
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)


# ==================================================
# REQUEST MODELS
# ==================================================

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: SecretStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr


class EmailVerificationRequest(LoginRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^[0-9]{8}$")
    new_password: SecretStr
    confirm_password: SecretStr


# ==================================================
# SECURITY CONFIGURATION
# ==================================================

DUMMY_HASH = hash_password(
    "DummyPasswordForVerification"
)


TRUSTED_ORIGINS = {
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (8000, 5173, 5174, 5175)
}


def check_origin(request: Request):

    origin = request.headers.get("origin")

    if origin and origin not in TRUSTED_ORIGINS:

        raise HTTPException(
            status_code=403,
            detail="Untrusted request origin"
        )


# ==================================================
# RATE LIMITING
# ==================================================

def enforce_rate_limit(
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int
):

    if not allow_request(
        scope,
        identifier,
        limit,
        window_seconds
    ):

        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Please try again later."
        )


def limit_password_checks(
    request: Request,
    email: str
):

    client_ip = (
        request.client.host
        if request.client else "unknown"
    )

    enforce_rate_limit(
        "password-check-ip",
        client_ip,
        60,
        900
    )

    enforce_rate_limit(
        "password-check-email",
        email.strip().lower(),
        10,
        900
    )


# ==================================================
# USER REGISTRATION
# ==================================================

@router.post("/register", status_code=201)
def register_user(
    user: RegisterRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    client_ip = (
        request.client.host
        if request.client else "unknown"
    )

    enforce_rate_limit(
        "registration-ip",
        client_ip,
        5,
        3600
    )

    name = user.full_name.strip()
    email = user.email.lower()
    password = user.password.get_secret_value()

    if len(name) < 2:

        raise HTTPException(
            status_code=400,
            detail="Enter a valid full name."
        )

    if not 8 <= len(password) <= 128:

        raise HTTPException(
            status_code=400,
            detail="Password must contain 8 to 128 characters."
        )

    hashed_password = hash_password(password)

    with get_db() as conn:

        cursor = conn.execute("""
            INSERT INTO users (
                full_name,
                email,
                password_hash
            )
            VALUES (?, ?, ?)
            ON CONFLICT(email) DO NOTHING
        """, (
            name,
            email,
            hashed_password
        ))

        if cursor.rowcount == 0:

            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists."
            )

        user_id = cursor.lastrowid

    # Registration email is sent after OTP verification.

    return {
        "success": True,
        "message": "Account created successfully",
        "user": {
            "id": user_id,
            "full_name": name,
            "email": email
        }
    }


# ==================================================
# USER LOGIN
# ==================================================

@router.post("/login")
def login_user(
    user: LoginRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    limit_password_checks(
        request,
        user.email
    )

    email = user.email.lower()
    password = user.password.get_secret_value()

    if len(password) > 128:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    with get_db() as conn:

        account = conn.execute("""
            SELECT *
            FROM users
            WHERE email = ?
        """, (email,)).fetchone()

    stored_hash = (
        account["password_hash"]
        if account else DUMMY_HASH
    )

    valid_password = verify_password(
        password,
        stored_hash
    )

    if account is None or not valid_password:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not account["email_verified"]:

        raise HTTPException(
            status_code=403,
            detail={
                "code": "EMAIL_VERIFICATION_REQUIRED",
                "message": "Please verify your email before logging in."
            }
        )

    old_token = request.cookies.get(COOKIE_NAME)

    if old_token:
        delete_session(old_token)

    token = create_session(account["id"])

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="strict",
        max_age=SESSION_DURATION,
        path="/"
    )

    response.headers["Cache-Control"] = "no-store"

    background_tasks.add_task(
        send_login_email,
        account["email"],
        account["full_name"]
    )

    return {
        "success": True,
        "message": "Login successful",
        "user": {
            "id": account["id"],
            "full_name": account["full_name"],
            "email": account["email"]
        }
    }


# ==================================================
# CURRENT USER
# ==================================================

@router.get("/me")
def current_user(
    response: Response,
    user: dict = Depends(get_current_user)
):

    response.headers["Cache-Control"] = "no-store"

    return {
        "success": True,
        "user": user
    }


# ==================================================
# LOGOUT
# ==================================================

@router.post("/logout")
def logout_user(
    request: Request,
    response: Response
):

    check_origin(request)

    token = request.cookies.get(COOKIE_NAME)

    if token:
        delete_session(token)

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="strict"
    )

    response.headers["Cache-Control"] = "no-store"

    return {
        "success": True,
        "message": "Logged out successfully"
    }


# ==================================================
# EMAIL VERIFICATION ACCOUNT CHECK
# ==================================================

def get_otp_account(
    user: LoginRequest,
    request: Request
):

    limit_password_checks(
        request,
        user.email
    )

    email = user.email.lower()
    password = user.password.get_secret_value()

    if len(password) > 128:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    with get_db() as conn:

        account = conn.execute("""
            SELECT *
            FROM users
            WHERE email = ?
        """, (email,)).fetchone()

    stored_hash = (
        account["password_hash"]
        if account else DUMMY_HASH
    )

    valid_password = verify_password(
        password,
        stored_hash
    )

    if account is None or not valid_password:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    return dict(account)


# ==================================================
# REQUEST EMAIL VERIFICATION OTP
# ==================================================

@router.post("/request-verification")
def request_verification(
    user: LoginRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    account = get_otp_account(user, request)

    if account["email_verified"]:

        return {
            "success": True,
            "email_verified": True,
            "message": "Email already verified."
        }

    code = generate_otp(account["id"])

    background_tasks.add_task(
        send_verification_email,
        account["email"],
        account["full_name"],
        code
    )

    return {
        "success": True,
        "email_verified": False,
        "message": "Verification code requested."
    }


# ==================================================
# VERIFY EMAIL OTP
# ==================================================

@router.post("/verify-email")
def verify_email(
    user: EmailVerificationRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    account = get_otp_account(user, request)

    if account["email_verified"]:

        return {
            "success": True,
            "email_verified": True,
            "message": "Email already verified."
        }

    success = verify_otp(
        account["id"],
        user.code
    )

    if not success:

        raise HTTPException(
            status_code=400,
            detail="Invalid or expired OTP."
        )

    background_tasks.add_task(
        send_registration_email,
        account["email"],
        account["full_name"]
    )

    return {
        "success": True,
        "email_verified": True,
        "message": "Email verified successfully."
    }


# ==================================================
# PASSWORD RECOVERY EMAIL PROCESSING
# ==================================================

def process_password_reset(email: str):

    try:

        if not allow_request(
            "password-reset-global",
            "all",
            100,
            86400
        ):
            return

        result = generate_reset_code(email)

        if result:

            send_password_reset_email(
                result["email"],
                result["full_name"],
                result["code"]
            )

    except Exception as error:

        logging.getLogger("uvicorn.error").warning(
            "Recovery email failed: %s",
            type(error).__name__
        )


# ==================================================
# FORGOT PASSWORD
# ==================================================

@router.post("/forgot-password")
def forgot_password(
    user: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    client_ip = (
        request.client.host
        if request.client else "unknown"
    )

    if not allow_request(
        "password-reset-request",
        client_ip,
        10,
        3600
    ):

        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later."
        )

    background_tasks.add_task(
        process_password_reset,
        user.email.lower()
    )

    return {
        "success": True,
        "message": (
            "If an eligible account exists, "
            "a recovery code will be sent."
        )
    }


# ==================================================
# RESET PASSWORD
# ==================================================

@router.post("/reset-password")
def reset_user_password(
    user: ResetPasswordRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    client_ip = (
        request.client.host
        if request.client else "unknown"
    )

    if not allow_request(
        "password-reset-submit",
        client_ip,
        30,
        900
    ):

        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Please try again later."
        )

    new_password = (
        user.new_password.get_secret_value()
    )

    confirm_password = (
        user.confirm_password.get_secret_value()
    )

    if new_password != confirm_password:

        raise HTTPException(
            status_code=400,
            detail="Passwords do not match."
        )

    if not 8 <= len(new_password) <= 128:

        raise HTTPException(
            status_code=400,
            detail="Password must contain 8 to 128 characters."
        )

    account = reset_password(
        user.email.lower(),
        user.code,
        new_password
    )

    if account is None:

        raise HTTPException(
            status_code=400,
            detail="Invalid or expired recovery code."
        )

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="strict"
    )

    response.headers["Cache-Control"] = "no-store"

    background_tasks.add_task(
        send_password_changed_email,
        account["email"],
        account["full_name"]
    )

    return {
        "success": True,
        "message": "Password reset successfully. Please log in."
    }
    
    # ==================================================
# ACCOUNT SETTINGS
# ==================================================

class UpdateNameRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)


class ChangePasswordRequest(BaseModel):
    current_password: SecretStr
    new_password: SecretStr
    confirm_password: SecretStr


# ==================================================
# UPDATE FULL NAME
# ==================================================

@router.post("/update-name")
def update_name(
    data: UpdateNameRequest,
    request: Request,
    response: Response,
    user: dict = Depends(get_current_user)
):

    check_origin(request)

    enforce_rate_limit(
        "change-name-user",
        str(user["id"]),
        10,
        3600
    )

    name = data.full_name.strip()

    if len(name) < 2:
        raise HTTPException(
            status_code=400,
            detail="Enter a valid full name."
        )

    with get_db() as conn:

        conn.execute("""
            UPDATE users
            SET full_name = ?
            WHERE id = ?
        """, (name, user["id"]))

        updated_user = conn.execute("""
            SELECT id, full_name, email
            FROM users
            WHERE id = ?
        """, (user["id"],)).fetchone()

    if updated_user is None:
        raise HTTPException(
            status_code=401,
            detail="Account unavailable."
        )

    response.headers["Cache-Control"] = "no-store"

    return {
        "success": True,
        "message": "Name updated successfully.",
        "user": dict(updated_user)
    }


# ==================================================
# CHANGE PASSWORD
# ==================================================

@router.post("/change-password")
def change_password(
    data: ChangePasswordRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user)
):

    check_origin(request)

    limit_password_checks(
        request,
        user["email"]
    )

    current_password = (
        data.current_password.get_secret_value()
    )

    new_password = (
        data.new_password.get_secret_value()
    )

    confirm_password = (
        data.confirm_password.get_secret_value()
    )

    if len(current_password) > 128:
        raise HTTPException(
            status_code=400,
            detail="Invalid current password."
        )

    if new_password != confirm_password:
        raise HTTPException(
            status_code=400,
            detail="Passwords do not match."
        )

    if not 8 <= len(new_password) <= 128:
        raise HTTPException(
            status_code=400,
            detail="Password must contain 8 to 128 characters."
        )

    if current_password == new_password:
        raise HTTPException(
            status_code=400,
            detail="New password must be different from the current password."
        )

    with get_db() as conn:

        account = conn.execute("""
            SELECT id, full_name, email, password_hash
            FROM users
            WHERE id = ?
        """, (user["id"],)).fetchone()

    if account is None or not verify_password(
        current_password,
        account["password_hash"]
    ):

        raise HTTPException(
            status_code=400,
            detail="Incorrect current password."
        )

    new_hash = hash_password(new_password)

    with get_db() as conn:

        cursor = conn.execute("""
            UPDATE users
            SET password_hash = ?
            WHERE id = ?
            AND password_hash = ?
        """, (
            new_hash,
            user["id"],
            account["password_hash"]
        ))

        if cursor.rowcount != 1:
            raise HTTPException(
                status_code=409,
                detail="Account credentials changed. Please log in again."
            )

        # Invalidate existing password recovery codes.

        conn.execute("""
            DELETE FROM password_resets
            WHERE user_id = ?
        """, (user["id"],))

        # Terminate existing login sessions.

        conn.execute("""
            DELETE FROM sessions
            WHERE user_id = ?
        """, (user["id"],))

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="strict"
    )

    response.headers["Cache-Control"] = "no-store"

    background_tasks.add_task(
        send_password_changed_email,
        account["email"],
        account["full_name"]
    )

    return {
        "success": True,
        "message": "Password changed successfully. Please log in again."
    }