from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.security import create_access_token, verify_password
from app.core.workspaces import workspaces_for_roles
from app.db.session import get_db
from app.models.identity import User
from app.schemas.auth import TokenRead, UserRead

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/token", response_model=TokenRead)
def issue_token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenRead(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserRead)
def read_me(user: User = Depends(get_current_user)):
    role_keys = [role.key for role in user.roles]
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "station_id": user.station_id,
        "roles": role_keys,
        "workspaces": workspaces_for_roles(role_keys),
    }
