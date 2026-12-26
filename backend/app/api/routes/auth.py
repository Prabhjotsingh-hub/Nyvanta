"""Authentication endpoints under /api/v1/auth."""

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import (
    get_client_ip,
    get_current_user,
    get_optional_current_user,
    get_request_id,
)
from app.api.schemas_auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    UserResponse,
)
from app.auth.csrf import enforce_cookie_csrf, verify_origin_allowed
from app.auth.rate_limit import (
    check_failed_login_lockout,
    clear_failed_login_attempts,
    enforce_rate_limit,
    record_failed_login_attempt,
)
from app.auth.security import constant_time_equals
from app.auth.service import (
    IssuedSession,
    authenticate_user,
    change_user_password,
    logout_session,
    register_user,
    rotate_refresh_token,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import NyvantaError, _build_error_payload
from app.infrastructure.database import get_db_session
from app.models.auth import User

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(response: Response, session: IssuedSession, settings: Settings) -> None:
    """Attach HttpOnly refresh cookie and readable CSRF double-submit cookie."""
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=session.raw_refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=f"{settings.api_v1_prefix}/auth",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=session.csrf_token,
        max_age=max_age,
        httponly=False,  # Intentionally readable by JS for double-submit X-CSRF-Token header
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=f"{settings.api_v1_prefix}/auth",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account (assigns default student role)",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    ip_address = get_client_ip(request)
    await enforce_rate_limit(
        bucket="auth_register",
        identifier=ip_address or "unknown",
        limit=10,
        window_seconds=900,
        settings=settings,
    )
    session = await register_user(
        db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        request_id=get_request_id(request),
        ip_address=ip_address,
        settings=settings,
    )
    _set_auth_cookies(response, session, settings)
    return AuthTokenResponse(
        access_token=session.access_token,
        expires_in=session.expires_in,
        user=UserResponse.from_model(session.user),
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate credentials and issue access JWT + HttpOnly refresh cookie",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    ip_address = get_client_ip(request)
    normalized_email = payload.email.strip().lower()

    await enforce_rate_limit(
        bucket="auth_login_ip",
        identifier=ip_address or "unknown",
        limit=15,
        window_seconds=900,
        settings=settings,
    )
    await check_failed_login_lockout(email=normalized_email, settings=settings)

    session, _ = await authenticate_user(
        db,
        email=payload.email,
        password=payload.password,
        request_id=get_request_id(request),
        ip_address=ip_address,
        settings=settings,
    )
    if session is None:
        await record_failed_login_attempt(email=normalized_email, settings=settings)
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    await clear_failed_login_attempts(email=normalized_email, settings=settings)
    _set_auth_cookies(response, session, settings)
    return AuthTokenResponse(
        access_token=session.access_token,
        expires_in=session.expires_in,
        user=UserResponse.from_model(session.user),
    )


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token cookie and issue a fresh access JWT",
)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse | JSONResponse:
    ip_address = get_client_ip(request)
    enforce_cookie_csrf(request, settings)
    await enforce_rate_limit(
        bucket="auth_refresh_ip",
        identifier=ip_address or "unknown",
        limit=30,
        window_seconds=300,
        settings=settings,
    )

    raw_refresh = request.cookies.get(settings.refresh_cookie_name)
    if not raw_refresh:
        err_resp = JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content=_build_error_payload(
                code="UNAUTHORIZED",
                message="Missing refresh token.",
                request=request,
            ),
        )
        _clear_auth_cookies(err_resp, settings)
        return err_resp

    try:
        session = await rotate_refresh_token(
            db,
            raw_refresh_token=raw_refresh,
            request_id=get_request_id(request),
            ip_address=ip_address,
            settings=settings,
        )
    except NyvantaError as exc:
        err_resp = JSONResponse(
            status_code=exc.status_code,
            content=_build_error_payload(
                code=exc.code,
                message=exc.message,
                request=request,
                details=exc.details,
            ),
        )
        _clear_auth_cookies(err_resp, settings)
        return err_resp

    _set_auth_cookies(response, session, settings)
    return AuthTokenResponse(
        access_token=session.access_token,
        expires_in=session.expires_in,
        user=UserResponse.from_model(session.user),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke current refresh session and clear auth cookies",
)
async def logout(
    request: Request,
    current_user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    # Always enforce Origin/Referer allowlist when origin headers are used in browsers.
    verify_origin_allowed(request, settings)

    # CSRF defense: accept EITHER valid double-submit CSRF cookie/header OR a valid
    # Bearer access JWT (custom Authorization headers are immune to cross-site form CSRF).
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
    csrf_header = request.headers.get("x-csrf-token")
    has_valid_csrf = False
    if csrf_cookie and csrf_header:
        has_valid_csrf = constant_time_equals(csrf_cookie, csrf_header)

    if not has_valid_csrf and current_user is None:
        enforce_cookie_csrf(request, settings)  # Raises 403 FORBIDDEN consistently

    raw_refresh = request.cookies.get(settings.refresh_cookie_name)
    await logout_session(
        db,
        raw_refresh_token=raw_refresh,
        actor_user_id=current_user.id if current_user else None,
        revoke_all_if_no_cookie=current_user is not None and not raw_refresh,
        request_id=get_request_id(request),
        ip_address=get_client_ip(request),
    )
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_auth_cookies(out, settings)
    return out


@router.post(
    "/change-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change authenticated user's password and invalidate all active sessions",
)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    await enforce_rate_limit(
        bucket="auth_change_pw",
        identifier=str(current_user.id),
        limit=5,
        window_seconds=900,
        settings=settings,
    )
    await change_user_password(
        db,
        user=current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        request_id=get_request_id(request),
        ip_address=get_client_ip(request),
    )
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="Password changed successfully. Please sign in again.")
