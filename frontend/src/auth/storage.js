// Зберігання JWT-токена в браузері. Якщо localStorage недоступний (приватний режим, політики
// браузера), токен живе лише в пам'яті сторінки: тоді після перезавантаження потрібен новий вхід.
const KEY = "cybersec.token";
let memoryToken = null;

export function loadToken() {
  try {
    const stored = globalThis.localStorage?.getItem(KEY);
    return stored ?? memoryToken;
  } catch {
    return memoryToken;
  }
}

export function saveToken(token) {
  memoryToken = token;
  try {
    globalThis.localStorage?.setItem(KEY, token);
  } catch {
    /* залишаємо токен лише в пам'яті */
  }
}

export function clearToken() {
  memoryToken = null;
  try {
    globalThis.localStorage?.removeItem(KEY);
  } catch {
    /* нічого видаляти */
  }
}
