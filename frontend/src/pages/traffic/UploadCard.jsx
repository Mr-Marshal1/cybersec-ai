import { useRef, useState } from "react";
import { describeError } from "../../api/describeError.js";
import { createBatch } from "../../api/traffic.js";
import { MAX_ROWS, UPLOAD_MAX_BYTES, formatBytes, newIdempotencyKey, validateFile } from "./format.js";

// Завантаження CSV. Один ключ ідемпотентності на вибраний файл: повторне надсилання після збою не створює дубль завдання
export default function UploadCard({ onAccepted }) {
  const [file, setFile] = useState(null);
  const [problem, setProblem] = useState(null); // файл не пройшов перевірку в браузері: надсилати нічого
  const [failure, setFailure] = useState(null); // відмова сервера: файл той самий, повторити можна
  const [busy, setBusy] = useState(false);
  const keyRef = useRef(null);
  const [inputKey, setInputKey] = useState(0); // зміна key очищає поле вибору файлу після успіху

  const choose = (event) => {
    const chosen = event.target.files?.[0] ?? null;
    setFile(chosen);
    setFailure(null);
    setProblem(chosen ? validateFile(chosen) : null);
    keyRef.current = chosen ? newIdempotencyKey() : null; // новий файл — нове завдання
  };

  const submit = async (event) => {
    event.preventDefault();
    if (busy) return;
    const invalid = validateFile(file);
    if (invalid) return setProblem(invalid);
    setBusy(true);
    setFailure(null);
    try {
      const { data, status } = await createBatch(file, keyRef.current);
      setFile(null);
      keyRef.current = null;
      setInputKey((value) => value + 1);
      onAccepted(data, status === 200); // 200 означає, що це повтор: сервер повернув наявне завдання
    } catch (error) {
      setFailure(describeError(error)); // ключ лишається: повторна спроба з тим самим файлом безпечна
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card">
      <h2>Завантажити файл із мережевими потоками</h2>
      <p className="muted">
        Формат CSV у стилі UNSW-NB15: перший рядок — назви колонок, далі по одному рядку на потік. Максимум {formatBytes(UPLOAD_MAX_BYTES)} та{" "}
        {MAX_ROWS.toLocaleString("uk-UA").replace(/\s/g, " ")} рядків. Наявність обов'язкових колонок перевіряє сервер.
      </p>
      <form onSubmit={submit} noValidate>
        <label className="field">
          <span>CSV-файл</span>
          <input key={inputKey} type="file" accept=".csv,text/csv" onChange={choose} disabled={busy} />
        </label>
        {file && !problem && (
          <p className="muted small">
            Обрано: <strong className="break">{file.name}</strong> ({formatBytes(file.size)})
          </p>
        )}
        {(problem || failure) && (
          <p className="alert alert-bad" role="alert">
            {problem ?? failure}
          </p>
        )}
        <button type="submit" className="btn btn-primary" disabled={busy || !file || Boolean(problem)}>
          {busy ? "Завантаження…" : "Завантажити й проаналізувати"}
        </button>
      </form>
    </section>
  );
}
