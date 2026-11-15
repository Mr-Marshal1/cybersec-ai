// Завантаження даних із скасуванням застарілого запиту. Під час перезавантаження залишає попередні дані
// (data) і виставляє loading: тож інтерфейс не блимає, а компонент може показати «оновлюється».
import { useCallback, useEffect, useState } from "react";

export function useQuery(load, deps) {
  const [state, setState] = useState({ loading: true, data: undefined, error: null });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState((current) => ({ ...current, loading: true, error: null }));
    load(controller.signal).then(
      (data) => setState({ data, loading: false, error: null }),
      (error) => {
        if (error?.name !== "AbortError") setState((current) => ({ ...current, loading: false, error }));
      },
    );
    return () => controller.abort();
    // load змінюється щоразу: перезапуск керується лише переліком deps і ручним reload
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((value) => value + 1), []);
  const mutate = useCallback((data) => setState((current) => ({ ...current, data })), []);
  return { ...state, reload, mutate };
}
