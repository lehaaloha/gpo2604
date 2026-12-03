import numpy as np

from transformers import pipeline
import networkx as nx

from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.decomposition import LatentDirichletAllocation




class ReviewAnalyzer:
    def __init__(self, nlp, embedding_model):
        self.nlp = nlp
        self.embedding_model = embedding_model

        self.sentiment = pipeline(
            "sentiment-analysis",
            model="cointegrated/rubert-tiny-sentiment-balanced",
            top_k=None
        )


    def split_sentences(self, text: str) -> list[str]:
        doc = self.nlp(text)

        return [
            sentence.text.strip() for sentence in doc.sents
        ]

    def analyze_sentiment(self, sentences: list[str]) -> list[dict]:
        results = []

        predictions = self.sentiment(sentences)

        for sentence, prediction in zip(sentences, predictions):
            best = max(
                prediction,
                key=lambda item: item["score"]
            )

            results.append({
                "sentence": sentence,
                "sentiment": best["label"].lower(),
                "confidence": float(best["score"])
            })

        return results

    def extract_key_sentences(
            self,
            sentences: list[str],
            top_k: int = 3
    ) -> list[dict]:

        if len(sentences) <= top_k:
            return [
                {
                    "sentence": sentence,
                    "score": 1.0
                }
                for sentence in sentences
            ]

        embeddings = self.embedding_model.encode(
            sentences,
            normalize_embeddings=True
        )

        similarity_matrix = cosine_similarity(embeddings)

        np.fill_diagonal(similarity_matrix, 0)

        graph = nx.from_numpy_array(similarity_matrix)

        scores = nx.pagerank(graph)

        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        return [
            {
                "sentence": sentences[index],
                "score": float(score)
            }
            for index, score in ranked[:top_k]
        ]

    def _lemmatize_for_lda(self, text: str) -> str:
        doc = self.nlp(text.lower())

        tokens = []

        for token in doc:
            if token.is_alpha and not token.is_stop:
                tokens.append(token.lemma_)

        return " ".join(tokens)

    def analyze_topics(
            self,
            reviews: list[str],
            n_topics: int = 5,
            n_top_words: int = 5
                       ):

        processed_reviews = [
            self._lemmatize_for_lda(review)
            for review in reviews
        ]

        vectorizer = CountVectorizer(
            min_df=1,
            max_df=0.95
        )

        matrix = vectorizer.fit_transform(processed_reviews)

        lda = LatentDirichletAllocation(
            n_components=n_topics,
            random_state=42,
            learning_method="batch"
        )

        document_topics = lda.fit_transform(matrix)

        words = vectorizer.get_feature_names_out()

        topics = []

        for topic_index, topic in enumerate(lda.components_):
            top_indices = topic.argsort()[-n_top_words:][::-1]

            top_words = [
                words[index] for index in top_indices
            ]

            topics.append({
                "topic": topic_index,
                "words": top_words
            })

        review_topics = []

        for review_index, distribution in enumerate(document_topics):
            best_topic = distribution.argmax()

            review_topics.append({
                "review_index": review_index,
                "topic": int(best_topic),
                "distribution": [
                    float(value)
                    for value in distribution
                ]
            })


        return {
            "topics": topics,
            "reviews": review_topics
        }

    def attach_skills(
            self,
            sentiment_results: list[dict],
            skill_extractor
    ) -> list[dict]:

        results = []

        for item in sentiment_results:
            doc = self.nlp(item["sentence"])

            skills = skill_extractor.extract(doc)

            results.append({
                **item,
                "skills": skills,
            })

        return results