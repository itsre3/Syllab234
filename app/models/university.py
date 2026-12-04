from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

class University(TimestampMixin, Base):
    __tablename__ = "universities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    abbreviation: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    faculties = relationship("Faculty", back_populates="university", cascade="all, delete-orphan", passive_deletes=True)
    profiles = relationship("Profile", back_populates="university")
    courses = relationship("Course", back_populates="university")
    materials = relationship("Material", back_populates="university")