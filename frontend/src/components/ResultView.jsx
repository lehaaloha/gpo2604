import '../pages/ResultPage.css';

// Статус проверки открытого ответа: что показываем кандидату
const TEXT_STATUS = {
  assessed: 'Оценено',
  needs_review: 'Ожидает проверки',
  unavailable: 'Ожидает проверки',
  missing_reference: 'Ожидает проверки',
  pending: 'Ожидает проверки',
  unanswered: 'Нет ответа',
};

function scoreLevel(score) {
  if (score >= 70) return 'high';
  if (score >= 40) return 'mid';
  return 'low';
}

function ResultView({ result }) {
  const isReview = result.status === 'in_review';
  const textAssessments = result.text_assessments ?? [];

  return (
    <div className="rv">
      <div className={isReview ? 'rp-banner review' : 'rp-banner done'}>
        {result.message}
      </div>

      <section className="rp-card">
        <h2>Вопросы с выбором ответа</h2>
        {result.max_score > 0 ? (
          <>
            <div className="rp-score">
              <span className="rp-score-value">{result.score}</span>
              <span className="rp-score-max">из {result.max_score}</span>
            </div>
            <div className="rp-bar">
              <div className="rp-bar-fill high" style={{ width: `${result.percent}%` }} />
            </div>
            <p className="rp-muted">{result.percent}% верных ответов</p>
          </>
        ) : (
          <p className="rp-muted">В этом тестировании нет вопросов с выбором ответа.</p>
        )}
      </section>

      {textAssessments.length > 0 && (
        <section className="rp-card">
          <h2>Открытые вопросы</h2>
          {textAssessments.map((item) => (
            <div className="rp-item" key={item.question_id}>
              <p className="rp-item-question">{item.question}</p>
              <div className="rp-item-row">
                <span className={item.score === null ? 'rp-tag' : 'rp-tag done'}>
                  {TEXT_STATUS[item.status] ?? 'Ожидает проверки'}
                </span>
                {item.score !== null && (
                  <>
                    <div className="rp-bar small">
                      <div
                        className={`rp-bar-fill ${scoreLevel(item.score)}`}
                        style={{ width: `${Math.round(item.score)}%` }}
                      />
                    </div>
                    <span className="rp-item-score">{Math.round(item.score)} / 100</span>
                  </>
                )}
              </div>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}

export default ResultView;