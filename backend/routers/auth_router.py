from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth import LocalAuthProvider, create_access_token
from database import get_db
from schemas import LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])

_auth_provider = LocalAuthProvider()


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = _auth_provider.authenticate(body.email, body.password, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không đúng",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(data={"sub": str(user.id)})
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user_id=user.id,
        email=user.email,
        role=user.role,
        full_name=user.full_name,
    )
