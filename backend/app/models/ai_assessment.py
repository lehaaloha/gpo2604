from datetime import datetime

from sqlalchemy import BigInteger, Float, JSON, String, TIMESTAMP, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AiAssessment(Base):
    """Результат автоматической проверки открытого ответа."""

    __tablename__ = "ai_assessments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    score: Mapped[float | None] = mapped_column(Float)
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
