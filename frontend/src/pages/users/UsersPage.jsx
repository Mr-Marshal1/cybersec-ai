import { useState } from "react";
import { describeError } from "../../api/describeError.js";
import { listUsers, updateUser } from "../../api/users.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { useQuery } from "../../hooks/useQuery.js";
import { formatDateTime } from "../check/format.js";
import NewUserForm from "./NewUserForm.jsx";
import { ROLE_OPTIONS, activeLabel, appendUser, isSelf, replaceUser } from "./format.js";

// Користувачі (лише адміністратор): список, створення, зміна ролі, деактивація. Видалення навмисно немає
export default function UsersPage() {
  const { user: me } = useAuth();
  const { data, loading, error, reload, mutate } = useQuery((signal) => listUsers(signal), []);
  // Стан кожного рядка окремо: { [id]: { busy, error } }, щоб збій в одному рядку не торкався решти
  const [rowState, setRowState] = useState({});

  const patchRow = (id, patch) => setRowState((current) => ({ ...current, [id]: { ...current[id], ...patch } }));

  const change = async (user, patch) => {
    patchRow(user.id, { busy: true, error: null });
    try {
      const updated = await updateUser(user.id, patch);
      mutate(replaceUser(data, updated));
      patchRow(user.id, { busy: false, error: null });
    } catch (failure) {
      patchRow(user.id, { busy: false, error: describeError(failure) });
    }
  };

  const onCreated = (created) => (data ? mutate(appendUser(data, created)) : reload());

  return (
    <>
      <h1>Користувачі</h1>
      <p className="muted">
        Облікові записи створює лише адміністратор. Користувачів не видаляють, а деактивують: деактивований акаунт не може ввійти,
        а його поточна сесія завершується при наступному запиті.
      </p>

      <NewUserForm onCreated={onCreated} />

      <section className="card">
        <h2>Список користувачів</h2>
        {error && (
          <p className="alert alert-bad">
            {error.message}{" "}
            <button type="button" className="btn btn-outline" onClick={reload}>
              Спробувати ще раз
            </button>
          </p>
        )}
        {loading && !data && !error && <p className="muted">Завантаження…</p>}
        {data && (
          <div className="table-wrap" aria-busy={loading}>
            <table className="table users">
              <thead>
                <tr>
                  <th className="num">№</th>
                  <th>Email</th>
                  <th>Ім'я</th>
                  <th>Роль</th>
                  <th>Статус</th>
                  <th>Створено</th>
                </tr>
              </thead>
              <tbody>
                {data.map((user) => {
                  const state = rowState[user.id] ?? {};
                  const self = isSelf(user, me);
                  const locked = self || state.busy;
                  return (
                    <tr key={user.id} className={user.is_active ? "" : "inactive"}>
                      <td className="num">{user.id}</td>
                      <td className="break">
                        {user.email}
                        {self && <span className="chip"> ви</span>}
                      </td>
                      <td className="break">{user.full_name}</td>
                      <td>
                        <select
                          value={user.role}
                          disabled={locked}
                          aria-label={`Роль користувача ${user.email}`}
                          title={self ? "Власний обліковий запис змінювати не можна" : undefined}
                          onChange={(event) => change(user, { role: event.target.value })}
                        >
                          {ROLE_OPTIONS.map(([role, label]) => (
                            <option key={role} value={role}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <span className={`verdict verdict-${user.is_active ? "ok" : "muted"}`}>{activeLabel(user)}</span>{" "}
                        <button
                          type="button"
                          className="btn btn-outline small-btn"
                          disabled={locked}
                          title={self ? "Власний обліковий запис змінювати не можна" : undefined}
                          onClick={() => change(user, { is_active: !user.is_active })}
                        >
                          {user.is_active ? "Деактивувати" : "Активувати"}
                        </button>
                        {state.error && (
                          <p className="field-error" role="alert">
                            {state.error}
                          </p>
                        )}
                      </td>
                      <td className="nowrap">{formatDateTime(user.created_at)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="muted small">
          Зміну пароля в системі не передбачено: у разі втрати пароля адміністратор створює новий обліковий запис.
        </p>
      </section>
    </>
  );
}
