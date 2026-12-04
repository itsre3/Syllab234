from sqlalchemy import (
    Integer,
    String,
    ForeignKey,
    UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

class DepartmentalCurriculum(TimestampMixin, Base):
    __tablename__ = "departmental_curricula"
    __table_args__ = (
        UniqueConstraint(
            "department_id",
            "course_id",
            "level",
            "semester",
            name="uq_department_curriculum_course"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    semester: Mapped[str] = mapped_column(String(20), nullable=False)
    department = relationship("Department", back_populates="curricula")
    course = relationship("Course", back_populates="curricula")
