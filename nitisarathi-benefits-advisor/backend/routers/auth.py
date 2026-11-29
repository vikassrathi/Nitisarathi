"""
Authentication Router

Handles user signup, login, and session management.
Supports both email/password and Aadhaar OTP authentication.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, EmailStr, Field

from utils.dynamodb_client import UserStore

logger = logging.getLogger(__name__)

router = APIRouter()

# Initialize user store
user_store = UserStore()


# Request/Response Models
class SignupRequest(BaseModel):
    """User signup request."""
    email: EmailStr
    password: str = Field(..., min_length=6, description="Password (min 6 characters)")
    name: str = Field(..., min_length=1, max_length=100)
    phone: Optional[str] = Field(None, pattern=r"^\+?[0-9]{10,15}$")


class LoginRequest(BaseModel):
    """User login request."""
    email: EmailStr
    password: str


class OtpRequest(BaseModel):
    """Aadhaar OTP request."""
    aadhaar: str = Field(..., min_length=12, max_length=12, pattern=r"^\d{12}$")


class OtpVerifyRequest(BaseModel):
    """OTP verification request."""
    aadhaar: str = Field(..., min_length=12, max_length=12, pattern=r"^\d{12}$")
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class UserResponse(BaseModel):
    """User data response (without sensitive fields)."""
    user_id: str
    email: Optional[str] = None
    aadhaar_masked: Optional[str] = None
    name: str
    phone: Optional[str] = None


class AuthResponse(BaseModel):
    """Authentication response with token."""
    user: UserResponse
    token: str
    message: str = "Success"


class MessageResponse(BaseModel):
    """Simple message response."""
    message: str
    success: bool = True
    masked_aadhaar: Optional[str] = None


# Dependency for getting current user
async def get_current_user(authorization: Optional[str] = Header(None)) -> Optional[dict]:
    """
    Extract and validate user from Authorization header.

    Args:
        authorization: Bearer token from header

    Returns:
        User dict or None
    """
    if not authorization:
        return None

    # Extract token from "Bearer <token>"
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None

    token = parts[1]
    return user_store.get_user_by_token(token)


async def require_auth(user: Optional[dict] = Depends(get_current_user)) -> dict:
    """
    Dependency that requires authentication.

    Raises:
        HTTPException: If not authenticated
    """
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


# Aadhaar OTP Endpoints (Mock Implementation)
@router.post("/request-otp", response_model=MessageResponse)
async def request_otp(request: OtpRequest):
    """
    Request OTP for Aadhaar authentication.

    This is a MOCK implementation for demonstration purposes.
    In production, this would integrate with UIDAI's authentication API.

    - **aadhaar**: 12-digit Aadhaar number
    """
    aadhaar = request.aadhaar

    # Validate Aadhaar format
    if len(aadhaar) != 12 or not aadhaar.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Aadhaar number. Must be 12 digits."
        )

    # Mock: Always succeed
    masked = f"XXXX-XXXX-{aadhaar[-4:]}"
    logger.info(f"OTP requested for Aadhaar: {masked}")

    return MessageResponse(
        message="OTP sent successfully to your registered mobile number",
        success=True,
        masked_aadhaar=masked
    )


@router.post("/verify-otp", response_model=AuthResponse)
async def verify_otp(request: OtpVerifyRequest):
    """
    Verify OTP and authenticate user.

    This is a MOCK implementation for demonstration purposes.
    Any 6-digit OTP will be accepted.

    - **aadhaar**: 12-digit Aadhaar number
    - **otp**: 6-digit OTP
    """
    aadhaar = request.aadhaar
    otp = request.otp

    # Validate inputs
    if len(aadhaar) != 12 or not aadhaar.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Aadhaar number"
        )

    if len(otp) != 6 or not otp.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OTP. Must be 6 digits."
        )

    try:
        # Mock verification - always succeeds for any 6-digit OTP
        # Get or create user by Aadhaar
        auth_result = user_store.get_or_create_by_aadhaar(aadhaar)

        if not auth_result:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Authentication failed"
            )

        masked = f"XXXX-XXXX-{aadhaar[-4:]}"
        logger.info(f"User authenticated via Aadhaar OTP: {masked}")

        return AuthResponse(
            user=UserResponse(
                user_id=auth_result["user_id"],
                email=auth_result.get("email"),
                aadhaar_masked=masked,
                name=auth_result["name"],
                phone=auth_result.get("phone")
            ),
            token=auth_result["token"],
            message="Authentication successful"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"OTP verification error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication failed"
        )


# Legacy Email/Password Endpoints
@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(request: SignupRequest):
    """
    Create a new user account.

    - **email**: Valid email address (must be unique)
    - **password**: Password (minimum 6 characters)
    - **name**: Display name
    - **phone**: Optional phone number
    """
    try:
        # Create user
        user = user_store.create_user(
            email=request.email,
            password=request.password,
            name=request.name,
            phone=request.phone
        )

        if not user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists"
            )

        # Auto-login after signup
        auth_result = user_store.authenticate(request.email, request.password)

        if not auth_result:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Account created but login failed"
            )

        return AuthResponse(
            user=UserResponse(
                user_id=auth_result["user_id"],
                email=auth_result["email"],
                name=auth_result["name"],
                phone=auth_result.get("phone")
            ),
            token=auth_result["token"],
            message="Account created successfully"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Signup error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create account"
        )


@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest):
    """
    Login with email and password.

    Returns a bearer token for subsequent requests.
    """
    try:
        auth_result = user_store.authenticate(request.email, request.password)

        if not auth_result:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )

        return AuthResponse(
            user=UserResponse(
                user_id=auth_result["user_id"],
                email=auth_result["email"],
                name=auth_result["name"],
                phone=auth_result.get("phone")
            ),
            token=auth_result["token"],
            message="Login successful"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed"
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(user: dict = Depends(require_auth)):
    """
    Get current authenticated user's information.

    Requires Bearer token in Authorization header.
    """
    return UserResponse(
        user_id=user["user_id"],
        email=user.get("email"),
        aadhaar_masked=user.get("aadhaar_masked"),
        name=user["name"],
        phone=user.get("phone")
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(authorization: Optional[str] = Header(None)):
    """
    Logout and invalidate the current token.
    """
    if not authorization:
        return MessageResponse(message="Already logged out", success=True)

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return MessageResponse(message="Already logged out", success=True)

    token = parts[1]
    success = user_store.logout(token)

    return MessageResponse(
        message="Logged out successfully" if success else "Logout completed",
        success=True
    )
