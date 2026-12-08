from functools import lru_cache
from threading import Lock

from ner_module.competence_profile import CompetenceProfile
from ner_module.match_policy import MatchPolicy
from ner_module.resume_analyzer import ResumeAnalyzer
from ner_module.resume_sectionizer import ResumeSectionizer
from ner_module.skill_extractor import SkillExtractor
from ner_module.skill_matcher import SkillMatcher

_lock = Lock()

DEMO_RESUMES = [
    {
        "id": "python_backend",
        "label": "Алексей — Python Backend",
        "text": (
            "Петров Алексей\n"
            "Backend-разработчик\n\n"
            "Опыт работы\n"
            "ООО «Сибирские системы», 2022–2025\n"
            "Разработка REST API на Python и FastAPI, проектирование схем PostgreSQL.\n"
            "Контейнеризация сервисов в Docker.\n\n"
            "Ключевые навыки\n"
            "Python, FastAPI, PostgreSQL, Docker, Git\n\n"
            "Образование\n"
            "ТУСУР, 2022, Программная инженерия"
        ),
    },
    {
        "id": "csharp_dev",
        "label": "Мария — C# / .NET",
        "text": (
            "Сидорова Мария\n"
            "ОПЫТ РАБОТЫ:\n"
            "ООО «Томские технологии», 2023–2025\n"
            "Разработка корпоративных систем и интеграций.\n"
            "Навыки: C#, .NET, SQL Server, Docker, Git\n"
            "Хобби\n"
            "Шахматы, туризм"
        ),
    },
    {
        "id": "student_junior",
        "label": "Иван — Junior / Стажёр",
        "text": (
            "Иванов Иван, IT-инженер\n\n"
            "О себе\n"
            "Студент 3 курса ТУСУР. Пишу на C# и C, изучаю Python и Linux.\n\n"
            "Навыки\n"
            "C#, C++, .NET, Python, TCP/IP, HTTP, Git\n\n"
            "Проекты\n"
            "FinTracker — приложение для учёта личных финансов на C# и .NET."
        ),
    },
]

DEMO_VACANCIES = [
    {
        "id": "backend_python",
        "title": "Backend-разработчик (Python)",
        "required_skills": ["python", "fastapi", "sql", "docker", "kubernetes"],
    },
    {
        "id": "dotnet_backend",
        "title": "Backend-разработчик (C# / .NET)",
        "required_skills": ["c#", ".net", "sql", "docker", "git"],
    },
    {
        "id": "devops_engineer",
        "title": "DevOps-инженер",
        "required_skills": ["linux", "docker", "kubernetes", "git", "python"],
    },
]


@lru_cache(maxsize=1)
def _get_components():
    resume_analyzer = ResumeAnalyzer()
    skill_extractor = SkillExtractor(resume_analyzer.nlp)
    skill_matcher = SkillMatcher()
    sectionizer = ResumeSectionizer()
    profile_builder = CompetenceProfile()
    return resume_analyzer, skill_extractor, skill_matcher, sectionizer, profile_builder


def analyze_resume_against_vacancy(
    resume_text: str,
    required_skills: list[str],
    match_threshold: float = 0.55,
) -> dict:
    cleaned_required = [s.strip().lower() for s in required_skills if s.strip()]
    # Сохраняем порядок и убираем дубликаты
    cleaned_required = list(dict.fromkeys(cleaned_required))

    with _lock:
        resume_analyzer, skill_extractor, skill_matcher, sectionizer, profile_builder = _get_components()
        match_policy = MatchPolicy(match_threshold=match_threshold)

        resume_result = resume_analyzer.analyze(resume_text)
        resume_skills = skill_extractor.extract(resume_result["doc"])
        skill_frequency = skill_extractor.get_frequency(resume_skills)

        sections = sectionizer.split(resume_text)
        skills_by_section = {}
        for section_name, section_text in sections.items():
            section_doc = resume_analyzer.nlp(section_text)
            section_skills = skill_extractor.extract(section_doc)
            freq = skill_extractor.get_frequency(section_skills)
            if freq:
                skills_by_section[section_name] = freq

        candidate_skills = sorted({skill["canonical"] for skill in resume_skills})

        matching_results = []
        if cleaned_required:
            for skill in candidate_skills:
                best = skill_matcher.best_match(skill, cleaned_required)
                decision = match_policy.decide(
                    candidate_skill=best["skill"],
                    matched_skill=best["matched_skill"],
                    similarity=best["score"],
                )
                matching_results.append({
                    "candidate_skill": best["skill"],
                    "required_skill": best["matched_skill"],
                    "similarity": round(float(best["score"]), 3),
                    "status": decision["status"],
                    "reason": decision["reason"],
                })

        matched_required = {
            item["required_skill"]
            for item in matching_results
            if item["status"] == "match"
        }
        matched_skills = [s for s in cleaned_required if s in matched_required]
        missing_required = [s for s in cleaned_required if s not in matched_required]

        skill_coverage = (
            round(len(matched_required) / len(cleaned_required), 3)
            if cleaned_required
            else 0.0
        )

        profile = profile_builder.build(
            resume_skills=resume_skills,
            review_sentiments=[],
            matching_results=matching_results,
            required_skills=cleaned_required,
            skill_coverage=skill_coverage,
            key_sentences=[],
            review_topic={},
        )

    return {
        "skill_coverage": skill_coverage,
        "coverage_percent": round(skill_coverage * 100),
        "matched_required_skills": len(matched_required),
        "total_required_skills": len(cleaned_required),
        "matched_skills": matched_skills,
        "missing_required_skills": missing_required,
        "extracted_skills": skill_frequency,
        "skills_by_section": skills_by_section,
        "matching_results": matching_results,
        "required_skills_breakdown": profile["required_skills"],
    }