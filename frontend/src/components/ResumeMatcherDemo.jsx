import { useEffect, useState } from 'react';
import './ResumeMatcherDemo.css';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const REASON_LABELS = {
  exact: 'Точное совпадение',
  semantic: 'Семантическое (SBERT)',
  low_similarity: 'Ниже порога',
};

const SECTION_LABELS = {
  header: 'Шапка',
  experiences: 'Опыт работы',
  skills: 'Навыки',
  education: 'Образование',
  about: 'О себе',
  projects: 'Проекты',
  languages: 'Языки',
  additional: 'Дополнительно',
  hobbies: 'Хобби',
};

function ResumeMatcherDemo() {
  const [resumes, setResumes] = useState([]);
  const [vacancies, setVacancies] = useState([]);
  const [selectedResumeId, setSelectedResumeId] = useState('');
  const [selectedVacancyId, setSelectedVacancyId] = useState('');

  const [resumeText, setResumeText] = useState('');
  const [skillsInput, setSkillsInput] = useState('python, fastapi, sql, docker, kubernetes');
  const [threshold, setThreshold] = useState(0.55);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  useEffect(() => {
    fetch(`${API_URL}/api/resume-match/presets`)
      .then((res) => {
        if (!res.ok) throw new Error('Не удалось загрузить пресеты с бэкенда');
        return res.json();
      })
      .then((data) => {
        setResumes(data.resumes || []);
        setVacancies(data.vacancies || []);
        if (data.resumes?.length) {
          setSelectedResumeId(data.resumes[0].id);
          setResumeText(data.resumes[0].text);
        }
        if (data.vacancies?.length) {
          setSelectedVacancyId(data.vacancies[0].id);
          setSkillsInput(data.vacancies[0].required_skills.join(', '));
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  const handleSelectResume = (preset) => {
    setSelectedResumeId(preset.id);
    setResumeText(preset.text);
    setResult(null);
  };

  const handleSelectVacancy = (preset) => {
    setSelectedVacancyId(preset.id);
    setSkillsInput(preset.required_skills.join(', '));
    setResult(null);
  };

  const handleAnalyze = async () => {
    setError('');
    setResult(null);

    const requiredSkills = skillsInput
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    if (!resumeText.trim() || requiredSkills.length === 0) {
      setError('Заполните текст резюме и хотя бы один навык вакансии.');
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(`${API_URL}/api/resume-match/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          resume_text: resumeText,
          required_skills: requiredSkills,
          match_threshold: Number(threshold),
        }),
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Ошибка при анализе резюме');
      }
      setResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="rm-container">
      <div className="card rm-panel">
        <h2>Демонстрация ИИ-модуля: сравнение резюме с вакансией</h2>
        <p className="empty-hint">
          Выберите готовое резюме и вакансию (или отредактируйте текст вручную) и запустите анализ.
        </p>

        <div className="rm-presets-block">
          <span className="rm-label">Готовые резюме:</span>
          <div className="rm-chips">
            {resumes.map((r) => (
              <button
                key={r.id}
                type="button"
                className={`rm-chip ${selectedResumeId === r.id ? 'active' : ''}`}
                onClick={() => handleSelectResume(r)}
              >
                {r.label}
              </button>
            ))}
          </div>
        </div>

        <div className="rm-presets-block">
          <span className="rm-label">Готовые вакансии:</span>
          <div className="rm-chips">
            {vacancies.map((v) => (
              <button
                key={v.id}
                type="button"
                className={`rm-chip ${selectedVacancyId === v.id ? 'active' : ''}`}
                onClick={() => handleSelectVacancy(v)}
              >
                {v.title}
              </button>
            ))}
          </div>
        </div>

        <div className="rm-form-grid">
          <label className="rm-field">
            <span className="rm-label">Текст резюме</span>
            <textarea
              rows={10}
              value={resumeText}
              onChange={(e) => setResumeText(e.target.value)}
              placeholder="Вставьте текст резюме..."
            />
          </label>

          <div className="rm-side-fields">
            <label className="rm-field">
              <span className="rm-label">Требуемые навыки вакансии (через запятую)</span>
              <input
                type="text"
                value={skillsInput}
                onChange={(e) => setSkillsInput(e.target.value)}
                placeholder="python, sql, docker..."
              />
            </label>

            <label className="rm-field">
              <span className="rm-label">Порог семантического сходства (SBERT): {threshold}</span>
              <input
                type="range"
                min="0.3"
                max="0.95"
                step="0.05"
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
              />
            </label>

            <button
              type="button"
              className="rm-submit-btn"
              onClick={handleAnalyze}
              disabled={loading}
            >
              {loading ? 'Анализ (загрузка моделей)...' : 'Сравнить резюме с вакансией'}
            </button>

            {error && <div className="rm-error">{error}</div>}
          </div>
        </div>
      </div>

      {result && (
        <div className="rm-results">
          <div className="overview-grid">
            <div className="card stat-card">
              <span className="stat-label">Покрытие требований</span>
              <span className="stat-value">{result.coverage_percent}%</span>
              <div className="rm-progress">
                <div
                  className="rm-progress-fill"
                  style={{ width: `${result.coverage_percent}%` }}
                />
              </div>
            </div>

            <div className="card stat-card">
              <span className="stat-label">Закрыто требований</span>
              <span className="stat-value">
                {result.matched_required_skills} / {result.total_required_skills}
              </span>
            </div>

            <div className="card stat-card">
              <span className="stat-label">Найдено навыков в резюме</span>
              <span className="stat-value">{Object.keys(result.extracted_skills).length}</span>
            </div>
          </div>

          <div className="rm-two-col">
            <div className="card">
              <h3>Совпавшие требования</h3>
              <div className="rm-badges">
                {result.matched_skills.length > 0 ? (
                  result.matched_skills.map((skill) => (
                    <span key={skill} className="rm-pill rm-pill-ok">
                      {skill}
                    </span>
                  ))
                ) : (
                  <p className="empty-hint">Совпадений нет</p>
                )}
              </div>
            </div>

            <div className="card">
              <h3>Недостающие требования</h3>
              <div className="rm-badges">
                {result.missing_required_skills.length > 0 ? (
                  result.missing_required_skills.map((skill) => (
                    <span key={skill} className="rm-pill rm-pill-miss">
                      {skill}
                    </span>
                  ))
                ) : (
                  <p className="empty-hint">Все требования закрыты</p>
                )}
              </div>
            </div>
          </div>

          <div className="card">
            <h3>Детализация сопоставления навыков (SBERT)</h3>
            {result.matching_results.length === 0 ? (
              <p className="empty-hint">В резюме не найдено навыков из словаря модуля.</p>
            ) : (
              <table className="rm-table">
                <thead>
                  <tr>
                    <th>Навык из резюме</th>
                    <th>Ближайшее требование</th>
                    <th>Сходство</th>
                    <th>Статус</th>
                    <th>Причина</th>
                  </tr>
                </thead>
                <tbody>
                  {result.matching_results.map((item) => (
                    <tr key={`${item.candidate_skill}-${item.required_skill}`}>
                      <td><strong>{item.candidate_skill}</strong></td>
                      <td>{item.required_skill}</td>
                      <td>{Math.round(item.similarity * 100)}% ({item.similarity})</td>
                      <td>
                        <span
                          className={`rm-pill ${
                            item.status === 'match' ? 'rm-pill-ok' : 'rm-pill-neutral'
                          }`}
                        >
                          {item.status === 'match' ? 'Совпадает' : 'Не подходит'}
                        </span>
                      </td>
                      <td>{REASON_LABELS[item.reason] || item.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="card">
            <h3>Навыки по секциям резюме</h3>
            <div className="rm-sections">
              {Object.entries(result.skills_by_section).map(([section, skills]) => (
                <div key={section} className="rm-section-item">
                  <span className="rm-section-title">
                    {SECTION_LABELS[section] || section}
                  </span>
                  <div className="rm-badges">
                    {Object.entries(skills).map(([skill, count]) => (
                      <span key={skill} className="badge">
                        {skill} × {count}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default ResumeMatcherDemo;