from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError

from app.api.deps import SESSION_COOKIE, Config, CurrentUser, Db, RedisClient, SessionToken, Vault
from app.models import User
from app.schemas.api import ConsentGrant, Login, PasswordConfirmation, Registration
from app.schemas.sensitive import Profile
from app.services import auth, privacy, records

router = APIRouter()


def _start_session(response: Response, db: Db, config: Config, user_id) -> None:
    token = auth.create_session(db, user_id, config.session_days)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=config.session_days * 86400,
        httponly=True,
        secure=config.cookie_secure,
        samesite="strict",
    )


def _require_current_policy(config: Config, version: str) -> None:
    if version != config.policy_version:
        raise HTTPException(409, "the privacy policy version is outdated")


@router.post("/auth/register", status_code=201, tags=["auth"])
def register(data: Registration, request: Request, response: Response, db: Db, config: Config) -> dict:
    _require_current_policy(config, data.policy_version)
    profile = Profile(email=data.email, full_name=data.full_name, birth_date=data.birth_date)
    state = request.app.state
    try:
        user = records.register_user(
            db, state.keyring, state.index_key, profile, data.policy_version, data.language
        )
    except IntegrityError:
        raise HTTPException(409, "registration is not possible with this e-mail address") from None
    auth.set_password(db, user.id, data.password)
    _start_session(response, db, config, user.id)
    return {"id": user.id}


@router.post("/auth/login", status_code=204, tags=["auth"])
def login(data: Login, request: Request, response: Response, db: Db, redis: RedisClient, config: Config) -> None:
    try:
        user_id = auth.authenticate(
            db,
            redis,
            request.app.state.index_key,
            data.email,
            data.password,
            config.login_attempts,
            config.login_window_seconds,
        )
    except auth.TooManyAttempts:
        raise HTTPException(429, "too many attempts, try again later") from None
    except auth.InvalidCredentials:
        raise HTTPException(401, "e-mail or password is wrong") from None
    _start_session(response, db, config, user_id)


@router.post("/auth/logout", status_code=204, tags=["auth"])
def logout(response: Response, db: Db, token: SessionToken = None) -> None:
    if token:
        auth.revoke_session(db, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", tags=["account"])
def me(db: Db, vault: Vault) -> dict:
    user = db.get_one(User, vault.user_id)
    profile = vault.unseal(user.profile_enc, Profile, User.__tablename__, user.id)
    return {"id": user.id, "language": user.language, "timezone": user.timezone, **profile.model_dump()}


@router.get("/me/export", tags=["account"])
def export(request: Request, response: Response, db: Db, user_id: CurrentUser) -> dict:
    response.headers["Content-Disposition"] = 'attachment; filename="export.json"'
    return privacy.export_user(db, request.app.state.keyring, user_id)


@router.get("/me/consent", tags=["account"])
def consent(db: Db, user_id: CurrentUser) -> dict:
    return {"enabled": records.has_consent(db, user_id, records.HEALTH_PURPOSE)}


@router.post("/me/consent", status_code=204, tags=["account"])
def grant_consent(data: ConsentGrant, db: Db, user_id: CurrentUser, config: Config) -> None:
    _require_current_policy(config, data.policy_version)
    records.grant_consent(db, user_id, data.policy_version)


@router.delete("/me/consent", status_code=204, tags=["account"])
def withdraw_consent(db: Db, user_id: CurrentUser) -> None:
    privacy.withdraw_consent(db, user_id, records.HEALTH_PURPOSE)


@router.get("/me/sharing", tags=["account"])
def sharing(db: Db, user_id: CurrentUser) -> dict:
    return {"enabled": records.has_consent(db, user_id, records.SHARING_PURPOSE)}


@router.post("/me/sharing", status_code=204, tags=["account"])
def enable_sharing(data: ConsentGrant, db: Db, user_id: CurrentUser, config: Config) -> None:
    _require_current_policy(config, data.policy_version)
    records.require_consent(db, user_id)
    records.grant_consent(db, user_id, data.policy_version, records.SHARING_PURPOSE)


@router.delete("/me/sharing", status_code=204, tags=["account"])
def disable_sharing(db: Db, user_id: CurrentUser) -> None:
    privacy.withdraw_consent(db, user_id, records.SHARING_PURPOSE)


@router.post("/me/erase", status_code=204, tags=["account"])
def erase(data: PasswordConfirmation, response: Response, db: Db, user_id: CurrentUser) -> None:
    if not auth.verify_password(db, user_id, data.password):
        raise HTTPException(403, "password is wrong")
    privacy.erase_user(db, user_id)
    response.delete_cookie(SESSION_COOKIE)
