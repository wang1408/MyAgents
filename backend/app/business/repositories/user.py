from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.business.models.user import PatientProfile, User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def get_by_username(self, username: str) -> User | None:
        return self.session.scalar(select(User).where(User.username == username))

    def find_conflict(self, username: str, phone: str | None) -> User | None:
        filters = [User.username == username]
        if phone is not None:
            filters.append(User.phone == phone)
        return self.session.scalar(select(User).where(or_(*filters)))

    def add(self, user: User) -> User:
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user

    def update_profile(self, profile: PatientProfile) -> User:
        self.session.add(profile)
        self.session.commit()
        self.session.refresh(profile.user)
        return profile.user

