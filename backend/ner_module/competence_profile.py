from collections import defaultdict


class CompetenceProfile:
    SENTIMENT_VALUES = {
        "positive": 1.0,
        "neutral": 0.0,
        "negative": -1.0,
    }

    def build(
        self,
        resume_skills: list[dict],
        review_sentiments: list[dict],
        matching_results: list[dict],
        required_skills: list[str],
        skill_coverage: float,
        key_sentences: list[dict],
        review_topic: dict
    ) -> dict:

        profile = defaultdict(
            lambda: {
                "resume_frequency": 0,
                "review_frequency": 0,
                "sentiment_sum": 0.0,
                "confidence_sum": 0.0,
                "sentiment_count": 0,
            }
        )

        # 1. Навыки из резюме

        for skill in resume_skills:
            canonical = skill["canonical"]

            profile[canonical]["resume_frequency"] += 1

        # 2. Навыки и sentiment из review

        for item in review_sentiments:

            sentiment = item["sentiment"]
            confidence = item["confidence"]

            sentiment_value = self.SENTIMENT_VALUES[sentiment]

            for skill in item.get("skills", []):

                canonical = skill["canonical"]

                profile[canonical]["review_frequency"] += 1

                profile[canonical]["sentiment_sum"] += (
                    sentiment_value * confidence
                )

                profile[canonical]["confidence_sum"] += confidence
                profile[canonical]["sentiment_count"] += 1

        # 3. Формируем профиль навыков

        skills_result = {}

        for skill, data in profile.items():

            total_frequency = (
                data["resume_frequency"]
                + data["review_frequency"]
            )

            if data["sentiment_count"] > 0:

                average_sentiment = (
                    data["sentiment_sum"]
                    / data["sentiment_count"]
                )

                average_confidence = (
                    data["confidence_sum"]
                    / data["sentiment_count"]
                )

            else:

                average_sentiment = None
                average_confidence = None

            skills_result[skill] = {
                "resume_frequency": data["resume_frequency"],
                "review_frequency": data["review_frequency"],
                "total_frequency": total_frequency,
                "average_sentiment": average_sentiment,
                "average_confidence": average_confidence,
            }

        # 4. Формируем информацию по требованиям

        required_result = {
            skill: {
                "matched": False,
                "candidate_skills": [],
                "best_similarity": 0.0,
            }
            for skill in required_skills
        }

        for item in matching_results:

            required = item["required_skill"]

            if required not in required_result:
                continue

            if item["status"] != "match":
                continue

            candidate = item["candidate_skill"]
            similarity = item["similarity"]

            required_result[required]["matched"] = True

            if candidate not in required_result[required]["candidate_skills"]:
                required_result[required]["candidate_skills"].append(
                    candidate
                )

            required_result[required]["best_similarity"] = max(
                required_result[required]["best_similarity"],
                similarity
            )

        # 5. Финальный профиль

        return {
            "skills": skills_result,

            "required_skills": required_result,

            "skill_coverage": skill_coverage,

            "key_sentences": key_sentences,

            "review_topic": review_topic
        }