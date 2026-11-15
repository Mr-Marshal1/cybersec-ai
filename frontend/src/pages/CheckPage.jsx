import { useRef, useState } from "react";
import { useAuth } from "../auth/AuthContext.jsx";
import { STAFF, hasRole } from "../auth/roles.js";
import CheckForm from "./check/CheckForm.jsx";
import CheckHistory from "./check/CheckHistory.jsx";
import CheckResult from "./check/CheckResult.jsx";

// Перевірка URL / листа на фішинг: форма → вердикт із поясненням → історія перевірок
export default function CheckPage() {
  const { user } = useAuth();
  const staff = hasRole(user, STAFF);
  const [result, setResult] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const resultRef = useRef(null);

  const show = (check) => {
    setResult(check);
    // Прокрутка до результату після відображення
    requestAnimationFrame(() => resultRef.current?.scrollIntoView?.({ behavior: "smooth", block: "nearest" }));
  };

  const handleChecked = (check) => {
    show(check);
    setReloadKey((key) => key + 1);
  };

  return (
    <>
      <h1>Перевірка URL / листа</h1>
      <p className="muted">
        Перевірте підозріле посилання або лист: система оцінить ризик фішингу моделлю й правилами та покаже, чому
        {staff ? "" : " (підозрілі випадки потрапляють до аналітика безпеки)"}.
      </p>

      <CheckForm onChecked={handleChecked} />

      <div ref={resultRef}>{result && <CheckResult check={result} canOpenAlerts={staff} />}</div>

      <CheckHistory staff={staff} reloadKey={reloadKey} selectedId={result?.id} onSelect={show} />
    </>
  );
}
