from fastapi import APIRouter, HTTPException, status

from app.schemas.resume_match import (
    PresetsResponse,
    ResumeMatchRequest,
    ResumeMatchResponse,
)
from app.services.resume_matching import (
    DEMO_RESUMES,
    DEMO_VACANCIES,
    analyze_resume_against_vacancy,
)

router = APIRouter(prefix="/api/resume-match", tags=["resume-match"])


@router.get("/presets", response_model=PresetsResponse)
def get_presets():
    return PresetsResponse(resumes=DEMO_RESUMES, vacancies=DEMO_VACANCIES)


@router.post("/analyze", response_model=ResumeMatchResponse)
def analyze_resume(data: ResumeMatchRequest):
    cleaned = [s.strip() for s in data.required_skills if s.strip()]
    if not cleaned:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Укажите хотя бы один требуемый навык вакансии",
        )
    try:
        return analyze_resume_against_vacancy(
            resume_text=data.resume_text,
            required_skills=cleaned,
            match_threshold=data.match_threshold,
        )
    except Exception as exc:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"Ошибка при работе ИИ-модуля: {exc}",
        ) from exc