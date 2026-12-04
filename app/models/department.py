from sqlalchemy import (
    Integer,
    String,
    ForeignKey,
    UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

class Department(TimestampMixin, Base):
    __tablename__ = "departments"

    __table_args__ = (
        UniqueConstraint(
            "faculty_id",
            "name",
            name="uq_department_faculty_name"
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    abbreviation: Mapped[str] = mapped_column(String(20), nullable=False)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculties.id", ondelete="CASCADE"), nullable=False, index=True)
    faculty = relationship("Faculty", back_populates="departments")
    profiles = relationship("Profile", back_populates="department")
    curricula = relationship("DepartmentalCurriculum", back_populates="department", cascade="all, delete-orphan")
