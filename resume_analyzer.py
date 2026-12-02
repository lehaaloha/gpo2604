import spacy

class ResumeAnalyzer:
    def __init__(self):
        self.nlp = spacy.load("ru_core_news_sm")

    def analyze(self, text: str) -> dict:
        doc = self.nlp(text)

        entities = []

        for ent in doc.ents:
            entities.append({
                "text": ent.text,
                "label": ent.label_,
            })

        return {
            "text": text,
            "doc": doc,
            "entities": entities,
        }