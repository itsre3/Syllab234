import hashlib
import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import Profile


@dataclass(frozen=True)
class AuthenticatedUser:
    profile: Profile
    image_url: str | None


def _profile_names(user: dict[str, object]) -> tuple[str, str]:
    name = user.get("name")
    if not isinstance(name, str) or not name.strip():
        email = user.get("email")
        if isinstance(email, str) and "@" in email:
            name = email.partition("@")[0].replace(".", " ").replace("_", " ")
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your authentication profile needs a display name.",
            )

    parts = name.strip().split()
    first_name = parts[0][:100]
    last_name = " ".join(parts[1:])[:100] if len(parts) > 1 else "Student"
    return first_name, last_name


def _username_for(auth_user_id: str, user: dict[str, object]) -> str:
    name = user.get("name")
    if not isinstance(name, str) or not name.strip():
        email = user.get("email")
        name = email.partition("@")[0] if isinstance(email, str) else "student"
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "student"
    suffix = hashlib.sha256(auth_user_id.encode("utf-8")).hexdigest()[:10]
    return f"{base[:19]}-{suffix}"


async def _get_or_create_profile(
    auth_user_id: str,
    user: dict[str, object],
    image_url: str | None,
    db: AsyncSession,
) -> Profile:
    profile = await db.scalar(
        select(Profile).where(Profile.auth_user_id == auth_user_id)
    )
    if profile is not None:
        if image_url and not profile.image_url:
            profile.image_url = image_url
            await db.commit()
        return profile

    first_name, last_name = _profile_names(user)
    profile = Profile(
        auth_user_id=auth_user_id,
        first_name=first_name,
        last_name=last_name,
        username=_username_for(auth_user_id, user),
        image_url=image_url,
        profile_completed=False,
    )
    db.add(profile)

    try:
        await db.commit()
        await db.refresh(profile)
        return profile
    except IntegrityError:
        await db.rollback()
        profile = await db.scalar(
            select(Profile).where(Profile.auth_user_id == auth_user_id)
        )
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Could not create your account profile. Please contact support.",
            )
        return profile


async def get_optional_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser | None:
    auth_url = settings.NEON_AUTH_BASE_URL.strip().rstrip("/")
    if auth_url:
        parsed_auth_url = urlparse(auth_url)
        if parsed_auth_url.scheme != "https" or not parsed_auth_url.netloc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="NEON_AUTH_BASE_URL must be a valid HTTPS URL.",
            )
    cookie = request.headers.get("cookie")
    if not auth_url or not cookie:
        return None

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{auth_url}/get-session",
                headers={"Cookie": cookie},
            )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable.",
        ) from exc

    if response.status_code in (401, 403):
        return None
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service could not validate the session.",
        )

    try:
        session_data = response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Authentication service returned an invalid session response.",
        ) from exc

    if not isinstance(session_data, dict) or not session_data.get("session"):
        return None
    auth_user = session_data.get("user")
    if not isinstance(auth_user, dict):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Authentication service returned an invalid user response.",
        )

    auth_user_id = auth_user.get("id")
    if not isinstance(auth_user_id, str) or not auth_user_id.strip():
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Authentication service returned an invalid user identity.",
        )

    image = auth_user.get("image")
    image_url = None
    if (
        isinstance(image, str)
        and len(image) <= 500
        and urlparse(image).scheme == "https"
        and urlparse(image).netloc
    ):
        image_url = image
    profile = await _get_or_create_profile(auth_user_id, auth_user, image_url, db)
    return AuthenticatedUser(profile=profile, image_url=image_url)


async def require_user(
    user: AuthenticatedUser | None = Depends(get_optional_user),
) -> AuthenticatedUser:
    if not settings.NEON_AUTH_BASE_URL.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "NEON_AUTH_BASE_URL must be configured before authenticated "
                "actions are available."
            ),
        )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
            headers={"WWW-Authenticate": "Cookie"},
        )
    return user


def require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    if not origin or not host:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A same-origin request is required.",
        )

    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != host.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin requests are not allowed.",
        )
