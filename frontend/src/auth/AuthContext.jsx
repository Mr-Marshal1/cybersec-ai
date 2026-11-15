// Стан автентифікації: хто увійшов, вхід, вихід, завершення сесії.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiRequest, setUnauthorizedHandler } from "../api/client.js";
import { clearToken, loadToken, saveToken } from "./storage.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  // loading: перевіряємо збережений токен; anonymous: не увійшов; authenticated: user заповнений
  const [state, setState] = useState(() => ({ status: loadToken() ? "loading" : "anonymous", user: null }));
  const [notice, setNotice] = useState(null);

  // Будь-який захищений запит із 401 завершує сесію: токен прострочений (60 хв) або акаунт деактивовано
  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearToken();
      setNotice("Сесію завершено. Увійдіть знову.");
      setState({ status: "anonymous", user: null });
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  // Відновлення сесії після перезавантаження сторінки
  useEffect(() => {
    if (state.status !== "loading") return undefined;
    let cancelled = false;
    apiRequest("/auth/me")
      .then((user) => {
        if (!cancelled) setState({ status: "authenticated", user });
      })
      .catch((error) => {
        if (cancelled || error.status === 401) return; // 401 уже оброблено в обробнику вище
        setNotice(error.message);
        setState({ status: "anonymous", user: null });
      });
    return () => {
      cancelled = true;
    };
  }, [state.status]);

  const login = useCallback(async (email, password) => {
    const token = await apiRequest("/auth/login", {
      method: "POST",
      form: { username: email.trim(), password },
      auth: false,
    });
    saveToken(token.access_token);
    try {
      const user = await apiRequest("/auth/me");
      setNotice(null);
      setState({ status: "authenticated", user });
      return user;
    } catch (error) {
      clearToken();
      throw error;
    }
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setNotice(null);
    setState({ status: "anonymous", user: null });
  }, []);

  const value = useMemo(
    () => ({ status: state.status, user: state.user, notice, login, logout }),
    [state, notice, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth потрібно викликати всередині <AuthProvider>");
  return context;
}
