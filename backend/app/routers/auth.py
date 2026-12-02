from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.security import (
    DUMMY_HASH, create_access_token, hash_password, verify_password,
)
from app.database import get_db
from app.models.user import Candidate, User, UserRole, UserStatus
from app.schemas.auth import (
    LoginRequest, RegisterRequest, TokenResponse, UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_response(user: User) -> UserResponse:
    return UserResponse(id=user.id, full_name=user.full_name, email=user.email, role=user.role.value)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    email = data.email.lower()

    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот email уже зарегистрирован")

    user = User(
        full_name=f"{data.first_name.strip()} {data.last_name.strip()}",
        email=email,
        phone=data.phone,
        password_hash=hash_password(data.password),
        role=UserRole.candidate,
    )
    user.candidate = Candidate()  # одна транзакция: users + candidates

    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # гонка: два запроса с одним email одновременно
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот email уже зарегистрирован")

    db.refresh(user)
    return _user_response(user)


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))

    # Проверяем хеш в любом случае, чтобы не выдавать, есть ли такой email
    password_ok = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not password_ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный email или пароль")
    if user.status != UserStatus.active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Аккаунт заблокирован")

    return TokenResponse(access_token=create_access_token(user.id), user=_user_response(user))


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return _user_response(user)
