from sentence_transformers import SentenceTransformer

class SkillMatcher:
    def __init__(self):
        self.model = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

    def similarity(self, skill1: str, skill2: str) -> float:
        # переводит слова в вектора(embeddings)
        embeddings = self.model.encode(
            [skill1, skill2],
            normalize_embeddings=True
        )
        return float(embeddings[0] @ embeddings[1]) # косинусное сходство


    def best_match(self, skill: str, required_skills: list[str]) -> dict:
        texts = [skill] + required_skills

        embeddings = self.model.encode(
            texts,
            normalize_embeddings=True
        )
        skill_embedding = embeddings[0]
        required_embeddings = embeddings[1:]

        scores = required_embeddings @ skill_embedding

        best_index = scores.argmax()

        return {
            "skill": skill,
            "matched_skill": required_skills[best_index],
            "score": float(scores[best_index])
        }