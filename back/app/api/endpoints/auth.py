from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import timedelta

from app.core.database import get_db
from app.core.security import create_access_token, verify_password, get_password_hash, verify_token
from app.core.config import settings
from app.schemas.user import UserCreate, User
from app.schemas.token import Token, LoginResponse
from app.crud import user as user_crud
from app.models.user import User as UserModel

router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_STR}/auth/login")


async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    import logging
    logging.info(f"Auth request with token: {token[:20]}...")  # Log first 20 chars for security
    
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        payload = verify_token(token)
        if payload is None:
            logging.warning("Token verification failed - invalid token")
            raise credentials_exception
        
        userid: int = int(payload.get("sub"))
        
        logging.info(f"Looking up user: {userid}")
        
        user = user_crud.get_user(db, user_id=userid)
        
        if user is None:
            logging.warning(f"User not found: {userid}")
            raise credentials_exception
        
        logging.info(f"User authenticated: {userid}")
        return user
        
    except Exception as e:
        logging.error(f"Authentication error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )


async def get_current_active_user(current_user: UserModel = Depends(get_current_user)):
    return current_user


@router.post("/register", response_model=User)
async def register(user: UserCreate, db: Session = Depends(get_db)):
    try:
        db_user = user_crud.get_user_by_email(db, email=user.email)
        if db_user:
            raise HTTPException(
                status_code=400,
                detail="Email already registered"
            )
        
        db_user = user_crud.get_user_by_phone(db, phone=user.ph_no)
        if db_user:
            raise HTTPException(
                status_code=400,
                detail="Phone number already registered"
            )
        
        db_user = user_crud.get_user_by_username(db, username=user.username)
        if db_user:
            raise HTTPException(
                status_code=400,
                detail="Username already taken"
            )
        
        # Create new user
        hashed_password = get_password_hash(user.password)
        return user_crud.create_user(db=db, user=user, hashed_password=hashed_password)
    except HTTPException:
        raise 
    except Exception as e:
        import logging
        logging.error(f"Registration error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Registration failed: {str(e)}"
        )


@router.post("/login", response_model=LoginResponse)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = user_crud.authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )
    
    return {
        "token": access_token,
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "ph_no": user.ph_no,
        }
    }


@router.get("/me")
async def read_users_me(current_user: UserModel = Depends(get_current_active_user)):
    return current_user


@router.put("/me")
async def update_user_me(
    user_update: dict,
    current_user: UserModel = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    try:
        update_data = {}
        
        if "username" in user_update:
            update_data["username"] = user_update["username"]
        
        if "email" in user_update:
            existing_user = user_crud.get_user_by_email(db, email=user_update["email"])
            if existing_user and existing_user.id != current_user.id:
                raise HTTPException(
                    status_code=400,
                    detail="Email already registered"
                )
            update_data["email"] = user_update["email"]
        
        if "full_name" in user_update:
            update_data["full_name"] = user_update["full_name"]
        
        if "ph_no" in user_update:
            update_data["ph_no"] = user_update["ph_no"]
        
        if "password" in user_update and user_update["password"]:
            if "current_password" in user_update and user_update["current_password"]:
                if not verify_password(user_update["current_password"], current_user.password):
                    raise HTTPException(
                        status_code=400,
                        detail="Current password is incorrect"
                    )
            update_data["password"] = get_password_hash(user_update["password"])
        
        for field, value in update_data.items():
            setattr(current_user, field, value)
        
        db.commit()
        db.refresh(current_user)
        
        return current_user
        
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logging.error(f"Profile update error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Profile update failed: {str(e)}"
        )


@router.post("/logout")
async def logout(current_user: UserModel = Depends(get_current_active_user)):
    return {"message": "Successfully logged out"}
