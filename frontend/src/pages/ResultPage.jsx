import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getResult } from '../services/tests';
import ResultView from '../components/ResultView';
import './ResultPage.css';

function ResultPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    getResult(id)
      .then(setResult)
      .catch((e) => {
        if (e.status === 409) {
          navigate(`/test/${id}`, { replace: true });
        } else {
          setError(typeof e.detail === 'string' ? e.detail : 'Не удалось загрузить результат');
        }
      });
  }, [id]);

  if (error) return <div className="rp"><p className="rp-message">{error}</p></div>;
  if (!result) return <div className="rp"><p className="rp-message">Загрузка…</p></div>;

  return (
    <div className="rp">
      <main className="rp-body">
        <h1 className="rp-title">Результат тестирования</h1>
        <ResultView result={result} />
        <button
          className="rp-btn"
          onClick={() => navigate('/cabinet', { state: { section: 'results' } })}
        >
          К моим результатам
        </button>
      </main>
    </div>
  );
}

export default ResultPage;