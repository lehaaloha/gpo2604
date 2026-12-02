// Авторизация через бэкенд: регистрация и вход (JWT).
// Токен и данные вошедшего хранятся в localStorage.

const SESSION_KEY = 'gpo_session';
const TOKEN_KEY = 'gpo_token';

// В БД роль HR называется hr_manager, во фронтенде — hr
const ROLE_MAP = { hr_manager: 'hr' };

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

// Регистрация: отправляем данные на бэкенд (POST /api/auth/register)
export async function register({ firstName, lastName, email, phone, password }) {
  try {
    const res = await fetch(`${API_URL}/api/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        first_name: firstName,
        last_name: lastName,
        email,
        phone,
        password,
      }),
    });

    if (res.ok) return { ok: true };

    const data = await res.json().catch(() => ({}));
    if (res.status === 409) return { ok: false, error: data.detail };
    if (res.status === 422) return { ok: false, error: 'Проверьте правильность введённых данных' };
    return { ok: false, error: 'Ошибка сервера, попробуйте позже' };
  } catch {
    return { ok: false, error: 'Нет связи с сервером' };
  }
}

// Вход: POST /api/auth/login, запоминаем токен и данные пользователя
export async function login(email, password) {
  try {
    const res = await fetch(`${API_URL}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: email.trim(), password }),
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      if (res.status === 401 || res.status === 403) {
        return { ok: false, error: data.detail || 'Неверный email или пароль' };
      }
      return { ok: false, error: 'Ошибка сервера, попробуйте позже' };
    }

    const session = {
      name: data.user.full_name,
      email: data.user.email,
      role: ROLE_MAP[data.user.role] || data.user.role,
    };
    localStorage.setItem(TOKEN_KEY, data.access_token);
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
    return { ok: true, session };
  } catch {
    return { ok: false, error: 'Нет связи с сервером' };
  }
}

// JWT-токен для запросов к API (или null, если не вошли)
export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

// Кто сейчас вошёл (или null, если никто)
export function getSession() {
  try {
    return JSON.parse(localStorage.getItem(SESSION_KEY));
  } catch {
    return null;
  }
}

// Выход
export function logout() {
  localStorage.removeItem(SESSION_KEY);
  localStorage.removeItem(TOKEN_KEY);
}
