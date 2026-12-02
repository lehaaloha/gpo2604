import json

from functools import lru_cache
from pathlib import Path

import resume_sectionizer
from resume_analyzer import ResumeAnalyzer
from resume_sectionizer import ResumeSectionizer
from skill_extractor import SkillExtractor
from skill_matcher import SkillMatcher
from match_policy import MatchPolicy
from review_analyzer import ReviewAnalyzer
from competence_profile import CompetenceProfile


def round_floats(obj, digits=3):
    if isinstance(obj, float):
        return round(obj, digits)

    if isinstance(obj, dict):
        return {
            key: round_floats(value, digits)
            for key, value in obj.items()
        }

    if isinstance(obj, list):
        return [
            round_floats(value, digits)
            for value in obj
        ]

    return obj

@lru_cache(maxsize=1)
def get_components():
    print("Loading model...")
    resume_analyzer = ResumeAnalyzer()

    skill_extractor = SkillExtractor(resume_analyzer.nlp)
    skill_matcher = SkillMatcher()

    match_policy = MatchPolicy(match_threshold=0.55)

    review_analyzer = ReviewAnalyzer(resume_analyzer.nlp, skill_matcher.model)

    profile_builder = CompetenceProfile()

    sectionizer = ResumeSectionizer

    return (
        resume_analyzer,
        skill_extractor,
        skill_matcher,
        match_policy,
        review_analyzer,
        profile_builder,
        sectionizer
    )


def analyze_candidate(
    resume: str,
    review: str,
    topic_result: dict,
    review_index: int,
    required_skills: list[str],
) -> dict:

    (
        resume_analyzer,
        skill_extractor,
        skill_matcher,
        match_policy,
        review_analyzer,
        profile_builder,
        sectionizer
    ) = get_components()

    # 1. RESUME ANALYSIS


    resume_result = resume_analyzer.analyze(resume)

    sections = sectionizer().split(resume)

    skills_by_section = {}

    for section_name, section_text in sections.items():
        section_doc = resume_analyzer.nlp(section_text)
        section_skills = skill_extractor.extract(section_doc)
        skills_by_section[section_name] = skill_extractor.get_frequency(section_skills)

    resume_skills = skill_extractor.extract(
        resume_result["doc"]
    )

    skill_frequency = skill_extractor.get_frequency(
        resume_skills
    )

    # 2. SKILL MATCHING

    candidate_skills = sorted({
        skill["canonical"]
        for skill in resume_skills
    })

    matching_results = []

    for skill in candidate_skills:

        best_match = skill_matcher.best_match(
            skill,
            required_skills
        )

        decision = match_policy.decide(
            candidate_skill=best_match["skill"],
            matched_skill=best_match["matched_skill"],
            similarity=best_match["score"],
        )

        matching_results.append({
            "candidate_skill": best_match["skill"],
            "required_skill": best_match["matched_skill"],
            "similarity": round(
                best_match["score"],
                3
            ),
            "status": decision["status"],
            "reason": decision["reason"],
        })

    matched_required = {
        item["required_skill"]
        for item in matching_results
        if item["status"] == "match"
    }

    missing_required = [
        skill
        for skill in required_skills
        if skill not in matched_required
    ]

    skill_coverage = (
        len(matched_required)
        / len(required_skills)
        if required_skills
        else 0.0
    )

    # 3. PERFORMANCE REVIEW

    sentences = review_analyzer.split_sentences(
        review
    )

    sentiment_results = (
        review_analyzer.analyze_sentiment(
            sentences
        )
    )

    # Adding discovered skills
    # to each sentence of review
    review_with_skills = (
        review_analyzer.attach_skills(
            sentiment_results,
            skill_extractor
        )
    )

    # Key proposals
    key_sentences = (
        review_analyzer.extract_key_sentences(
            sentences,
            top_k=3
        )
    )


    candidate_topic = topic_result["reviews"][review_index]

    

    # 4. COMPETENCE PROFILE

    competence_profile = profile_builder.build(
        resume_skills=resume_skills,
        review_sentiments=review_with_skills,
        matching_results=matching_results,
        required_skills=required_skills,
        skill_coverage=skill_coverage,
        key_sentences=key_sentences,
        review_topic=candidate_topic
    )

    # 5. FINAL RESULT

    result = {
        "summary": {
            "skill_coverage": skill_coverage,
            "matched_required_skills": len(matched_required),
            "total_required_skills": len(required_skills),
            "missing_required_skills": missing_required,
        },

        "resume": {
            "ner_entities": resume_result["entities"],
            "skills": skill_frequency,
            "skills_by_section": skills_by_section,
        },

        "skill_matching": {
            "results": matching_results,
            "missing_required": missing_required,
            "coverage": skill_coverage,
        },

        "performance_review": {
            "sentences": review_with_skills,
            "key_sentences": key_sentences,
            "review_topic": candidate_topic
        },

        "competence_profile": competence_profile,
    }

    return result


def save_result(
    result: dict,
    filename: str = "output.json",
):
    with open(
        filename,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=2,
        )


def main():
    # 1. Loading input data
    data_path = (
        Path(__file__).resolve().parent
        / "data"
        / "candidates.json"
    )

    with data_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    required_skills = data["required_skills"]
    candidates = data["candidates"]

    if not required_skills:
        raise ValueError("The list of required skills is missing.")

    if not candidates:
        raise ValueError("The list of candidates is missing.")
    # 2. Creating a combined corpus of reviews of LDA
    review_corpus = [
        candidate["review"] for candidate in candidates
    ]

    _, _, _, _, review_analyzer, _, sectionizer = get_components()
    topic_result = review_analyzer.analyze_topics(review_corpus)

    results = []

    for index, candidate in enumerate(candidates):
        candidate_id = candidate["candidate_id"]

        if "resume_file" in candidate:
            resume_path = data_path.parent / candidate["resume_file"]
            resume = resume_path.read_text(encoding="utf-8")
        else:
            resume = candidate["resume"]

        print(f"\nAnalyzing {candidate_id}...")

        result = analyze_candidate(
            resume=resume,
            review=candidate["review"],
            topic_result=topic_result,
            review_index=index,
            required_skills=required_skills
        )

        result = round_floats(result)

        # Saving ID together with result
        results.append({
            "candidate_id": candidate_id,
            **result,
        })

        print(
            f"Покрытие навыков: "
            f"{result['skill_matching']['coverage']:.1%}"
        )

        print(
            f"Отсутствующие навыки: "
            f"{result['skill_matching']['missing_required']}"
        )
        # временное, для доклада
        for item in result["skill_matching"]["results"]:
            print(f" {item['candidate_skill']:<11} -> {item['required_skill']:<11}"
                  f" {item['similarity']:.3f} {item['status']} ({item['reason']})")

    # 4. Saving results of all candidates
    output_path = (
        Path(__file__).resolve().parent
        / "output_batch.json"
    )

    save_result(
        {
            "required_skills": required_skills,
            "topics": topic_result["topics"],
            "candidate_count": len(results),
            "results": results,
        },
        filename=str(output_path),
    )

    print(f"\nCandidates processed: {len(results)}")
    print(f"Results saved in {output_path}")

if __name__ == "__main__":
    main()