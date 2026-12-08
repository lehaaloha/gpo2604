from pydantic import BaseModel, Field


class ResumePreset(BaseModel):
    id: str
    label: str
    text: str


class VacancyPreset(BaseModel):
    id: str
    title: str
    required_skills: list[str]


class PresetsResponse(BaseModel):
    resumes: list[ResumePreset]
    vacancies: list[VacancyPreset]


class ResumeMatchRequest(BaseModel):
    resume_text: str = Field(min_length=1, max_length=20000)
    required_skills: list[str] = Field(min_length=1)
    match_threshold: float = Field(default=0.55, ge=0.0, le=1.0)


class SkillMatchItem(BaseModel):
    candidate_skill: str
    required_skill: str
    similarity: float
    status: str  # "match" | "no_match"
    reason: str  # "exact" | "semantic" | "low_similarity"


class RequiredSkillStatus(BaseModel):
    matched: bool
    candidate_skills: list[str]
    best_similarity: float


class ResumeMatchResponse(BaseModel):
    skill_coverage: float
    coverage_percent: int
    matched_required_skills: int
    total_required_skills: int
    matched_skills: list[str]
    missing_required_skills: list[str]
    extracted_skills: dict[str, int]
    skills_by_section: dict[str, dict[str, int]]
    matching_results: list[SkillMatchItem]
    required_skills_breakdown: dict[str, RequiredSkillStatus]