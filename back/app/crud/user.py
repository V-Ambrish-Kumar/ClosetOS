from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.models.user import User
from app.schemas.user import UserCreate
from app.core.security import get_password_hash, verify_password


def get_user(db: Session, user_id: int):
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()

def get_user_by_phone(db: Session, phone: str):
    return db.query(User).filter(User.ph_no == phone).first()

def get_user_by_username(db: Session, username: str):
    return db.query(User).filter(User.username == username).first()


def get_users(db: Session, skip: int = 0, limit: int = 100):
    return db.query(User).offset(skip).limit(limit).all()


def create_user(db: Session, user: UserCreate, hashed_password: str):
    try:
        db_user = User(
            email=user.email,
            username=user.username,
            password=hashed_password,  # User model uses 'password' column for hashed_password
            full_name=user.full_name,
            ph_no=user.ph_no
        )
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        return db_user
    except Exception as e:
        db.rollback()
        import logging
        logging.error(f"Database error creating user: {str(e)}", exc_info=True)
        raise


def authenticate_user(db: Session, username: str, password: str):
    user = db.query(User).filter(
        or_(User.email == username, User.username == username, User.ph_no == username)
    ).first()
    if not user:
        return False
    if not verify_password(password, user.password):  # Use 'password' instead of 'hashed_password'
        return False
    return user


def update_user(db: Session, user_id: int, user_data):
    db_user = db.query(User).filter(User.id == user_id).first()
    if db_user:
        for key, value in user_data.dict(exclude_unset=True).items():
            setattr(db_user, key, value)
        db.commit()
        db.refresh(db_user)
    return db_user


def delete_user(db: Session, user_id: int):
    """Delete user from database"""
    return hard_delete_user(db, user_id)


def hard_delete_user(db: Session, user_id: int):
    """Hard delete user from database"""
    db_user = db.query(User).filter(User.id == user_id).first()
    if db_user:
        db.delete(db_user)
        db.commit()
        return True
    return False


def update_user_password(db: Session, user_id: int, new_password: str):
    """Update user password"""
    db_user = db.query(User).filter(User.id == user_id).first()
    if db_user:
        db_user.password = get_password_hash(new_password)  # Use 'password' instead of 'hashed_password'
        db.commit()
        db.refresh(db_user)
    return db_user
