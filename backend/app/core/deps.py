from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models.user import Candidate, User, UserRole, UserStatus

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Требуется авторизация",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    user_id = decode_access_token(creds.credentials)
    if user_id is None:
        raise unauthorized
    user = db.get(User, user_id)
    if user is None or user.status != UserStatus.active:
        raise unauthorized
    return user


def get_current_candidate(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Candidate:
    if user.role != UserRole.candidate:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Доступно только кандидатам")
    candidate = db.scalar(select(Candidate).where(Candidate.user_id == user.id))
    if candidate is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Профиль кандидата не найден")
    return candidate
