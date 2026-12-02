class MatchPolicy:
    def __init__(
            self,
            match_threshold: float = 0.55, # порог подходящего навыка
    ):
        self.match_threshold = match_threshold

    def decide(
            self,
            candidate_skill: str,
            matched_skill: str,
            similarity: float
        ) -> dict:

        candidate_skill = candidate_skill.lower().strip()
        matched_skill = matched_skill.lower().strip()

        # Exact match
        if candidate_skill == matched_skill:
            return {
                "status": "match",
                "reason": "exact",
            }

        # strong semantic match
        if similarity >= self.match_threshold:
            return {
                "status": "match",
                "reason": "semantic"
            }

        # weak match
        return {
            "status": "no_match",
            "reason": "low_similarity"
        }