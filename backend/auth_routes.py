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
import logging

from auth_rate_limit import allow_request

from password_reset_service import (
    generate_reset_code,
    reset_password
)

from email_service import (
    send_password_reset_email,
    send_password_changed_email
)

from email_service import send_verification_email

from email_service import (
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


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: SecretStr


@router.post("/register", status_code=201)
def register_user(
    user: RegisterRequest,
    background_tasks: BackgroundTasks
):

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
        """, (name, email, hashed_password))

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists."
            )

        user_id = cursor.lastrowid

    # Send registration email in the background.

    

    return {
        "success": True,
        "message": "Account created successfully",
        "user": {
            "id": user_id,
            "full_name": name,
            "email": email
        }
    }


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr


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


@router.post("/login")
def login_user(
    user: LoginRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks
):

    check_origin(request)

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

    # Send login security alert in the background.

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
class EmailVerificationRequest(LoginRequest):

    code: str = Field(
        pattern=r"^[0-9]{6}$"
    )


def get_otp_account(user: LoginRequest):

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


@router.post("/request-verification")
def request_verification(
    user: LoginRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    account = get_otp_account(user)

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


@router.post("/verify-email")
def verify_email(
    user: EmailVerificationRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    account = get_otp_account(user)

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


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr

    code: str = Field(
        pattern=r"^[0-9]{8}$"
    )

    new_password: SecretStr
    confirm_password: SecretStr
    
def verify_email(
    user: EmailVerificationRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    check_origin(request)

    account = get_otp_account(user)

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
    
    
    class ForgotPasswordRequest(BaseModel):
     email: EmailStr


class ResetPasswordRequest(BaseModel):

    email: EmailStr

    code: str = Field(
        pattern=r"^[0-9]{8}$"
    )

    new_password: SecretStr
    confirm_password: SecretStr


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