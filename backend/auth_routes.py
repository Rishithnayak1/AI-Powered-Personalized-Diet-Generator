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