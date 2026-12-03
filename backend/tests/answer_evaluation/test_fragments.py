import unittest

from pymorphy3 import MorphAnalyzer

from app.answer_evaluation.coverage.fragments import fragment_spans, split_statements


class FragmentSpanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.morph = MorphAnalyzer()

    def test_contrast_preserves_polarity_and_exact_source(self):
        answer = "  Код не сохраняет данные, но удаляет файл. "
        fragments = fragment_spans(answer, self.morph)
        self.assertEqual([fragment.text for fragment in fragments],
                         ["Код не сохраняет данные", "Код удаляет файл."])
        self.assertEqual(fragments[1].source, "удаляет файл.")
        for fragment in fragments:
            self.assertEqual(answer[fragment.start:fragment.end], fragment.source)

    def test_negation_on_second_clause_does_not_apply_to_first(self):
        result = split_statements("Код сохраняет данные и не удаляет файл.", self.morph)
        self.assertEqual(result, ["Код сохраняет данные", "Код не удаляет файл."])

    def test_safe_pronoun_resolution_preserves_student_words(self):
        answer = "Цикл позволяет выполнить одну и ту же последовательность действий несколько раз. Он проверяет условие."
        fragments = fragment_spans(answer, self.morph, resolve_pronouns=True)
        self.assertEqual(fragments[1].text, "Цикл проверяет условие.")
        self.assertEqual(fragments[1].source, "Он проверяет условие.")
        self.assertEqual(answer[fragments[1].start:fragments[1].end], fragments[1].source)

    def test_ambiguous_pronoun_is_preserved(self):
        answer = "Модуль уведомляет сервер. Он выключился."
        fragments = fragment_spans(answer, self.morph, resolve_pronouns=True)
        self.assertEqual(fragments[1].text, "Он выключился.")

    def test_conditional_claim_is_not_promoted_to_unconditional(self):
        sentence = "Если сервер принимает запрос, а база возвращает ответ, процесс продолжается."
        self.assertEqual(split_statements(sentence, self.morph), [sentence])

    def test_abbreviation_inside_sentence_keeps_the_context(self):
        sentence = "Сервер возвращает ошибку, т. е. отклоняет запрос. Клиент повторяет запрос."
        self.assertEqual(split_statements(sentence, self.morph), [
            "Сервер возвращает ошибку, т. е. отклоняет запрос.",
            "Клиент повторяет запрос.",
        ])

    def test_chunks_preserve_whitespace_and_offsets_in_source(self):
        answer = "  блок\tкоманд    выполнен полностью. "
        fragments = fragment_spans(answer, max_words=2)
        self.assertEqual([fragment.text for fragment in fragments], ["блок команд", "выполнен полностью."])
        self.assertEqual([fragment.source for fragment in fragments], ["блок\tкоманд", "выполнен полностью."])
        for fragment in fragments:
            self.assertEqual(answer[fragment.start:fragment.end], fragment.source)
