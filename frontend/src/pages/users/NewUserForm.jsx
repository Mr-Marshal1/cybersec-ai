import { useState } from "react";
import { createUser } from "../../api/users.js";
import { describeError } from "../../api/describeError.js";
import { EMPTY_FORM, NAME_MAX, PASSWORD_MAX, PASSWORD_MIN, ROLE_OPTIONS, newUserBody, validateNewUser } from "./format.js";

// Створення облікового запису адміністратором (публічної реєстрації в системі немає)
export default function NewUserForm({ onCreated }) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const errors = touched ? validateNewUser(form) : {};
  const set = (name) => (event) => {
    setForm((current) => ({ ...current, [name]: event.target.value }));
    setNotice(null);
  };

  const submit = async (event) => {
    event.preventDefault();
    setTouched(true);
    setError(null);
    if (Object.keys(validateNewUser(form)).length > 0) return;
    setBusy(true);
    try {
      const created = await createUser(newUserBody(form));
      onCreated(created);
      setForm(EMPTY_FORM);
      setTouched(false);
      setNotice(`Користувача ${created.email} створено.`);
    } catch (failure) {
      setError(describeError(failure));
    } finally {
      setBusy(false);
    }
  };

  const field = (name, label, props = {}) => (
    <label className="field" htmlFor={`new-${name}`}>
      <span>{label}</span>
      <input id={`new-${name}`} name={name} value={form[name]} onChange={set(name)} aria-invalid={errors[name] ? "true" : undefined} {...props} />
      {errors[name] && <span className="field-error">{errors[name]}</span>}
    </label>
  );

  return (
    <section className="card">
      <h2>Новий користувач</h2>
      {notice && (
        <p className="alert alert-ok" role="status">
          {notice}
        </p>
      )}
      <form onSubmit={submit} noValidate>
        <div className="fields-row">
          {field("email", "Email", { type: "email", autoComplete: "off", maxLength: 255 })}
          {field("full_name", "Ім'я", { autoComplete: "off", maxLength: NAME_MAX })}
        </div>
        <div className="fields-row">
          {field("password", `Пароль (${PASSWORD_MIN}–${PASSWORD_MAX} символів)`, { type: "password", autoComplete: "new-password", maxLength: PASSWORD_MAX })}
          <label className="field" htmlFor="new-role">
            <span>Роль</span>
            <select id="new-role" name="role" value={form.role} onChange={set("role")}>
              {ROLE_OPTIONS.map(([role, label]) => (
                <option key={role} value={role}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
        {error && (
          <p className="alert alert-bad" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? "Створюю…" : "Створити"}
        </button>
      </form>
    </section>
  );
}
