import assert from "node:assert/strict";
import { test } from "node:test";
import { EMPTY_FORM, ROLE_OPTIONS, activeLabel, appendUser, isSelf, newUserBody, replaceUser, validateNewUser } from "./format.js";

const valid = { email: "analyst@example.com", full_name: "Олена Аналітик", password: "Analyst-2026!", role: "analyst" };

test("validateNewUser: коректна форма без помилок", () => {
  assert.deepEqual(validateNewUser(valid), {});
});

test("validateNewUser: порожня форма — помилки за кожним обов'язковим полем", () => {
  const errors = validateNewUser(EMPTY_FORM);
  assert.deepEqual(Object.keys(errors).sort(), ["email", "full_name", "password"]);
});

test("validateNewUser: email, ім'я, пароль — межі й формат", () => {
  assert.match(validateNewUser({ ...valid, email: "no-at-sign" }).email, /коректний email/);
  assert.match(validateNewUser({ ...valid, email: "a@b" }).email, /коректний email/);
  assert.match(validateNewUser({ ...valid, email: "a b@c.com" }).email, /коректний email/);
  assert.equal(validateNewUser({ ...valid, email: "  A@B.com  " }).email, undefined);
  assert.match(validateNewUser({ ...valid, full_name: "   " }).full_name, /Вкажіть ім'я/);
  assert.match(validateNewUser({ ...valid, full_name: "x".repeat(256) }).full_name, /максимум 255/);
  assert.match(validateNewUser({ ...valid, password: "1234567" }).password, /щонайменше 8/);
  assert.equal(validateNewUser({ ...valid, password: "12345678" }).password, undefined);
  assert.match(validateNewUser({ ...valid, password: "x".repeat(129) }).password, /максимум 128/);
  assert.match(validateNewUser({ ...valid, role: "root" }).role, /Оберіть роль/);
});

test("newUserBody: крайні пробіли прибираються, пароль не змінюється", () => {
  assert.deepEqual(newUserBody({ email: " a@b.com ", full_name: "  Іван ", password: " p a ss 1 ", role: "user" }), {
    email: "a@b.com",
    full_name: "Іван",
    password: " p a ss 1 ",
    role: "user",
  });
});

test("ROLE_OPTIONS: від найвищих прав до найнижчих, з українськими підписами", () => {
  assert.deepEqual(ROLE_OPTIONS, [
    ["admin", "Адміністратор"],
    ["analyst", "Аналітик безпеки"],
    ["user", "Користувач"],
  ]);
});

test("replaceUser / appendUser: порядок зберігається, дубліката не створюється", () => {
  const users = [{ id: 1, role: "admin" }, { id: 2, role: "user" }];
  assert.deepEqual(replaceUser(users, { id: 2, role: "analyst" }), [{ id: 1, role: "admin" }, { id: 2, role: "analyst" }]);
  assert.deepEqual(replaceUser(users, { id: 9, role: "x" }), users);
  assert.equal(appendUser(users, { id: 3 }).length, 3);
  assert.equal(appendUser(users, { id: 2, role: "analyst" }).length, 2);
  assert.equal(users.length, 2, "вихідний масив не змінюється");
});

test("isSelf і activeLabel", () => {
  assert.equal(isSelf({ id: 1 }, { id: 1 }), true);
  assert.equal(isSelf({ id: 2 }, { id: 1 }), false);
  assert.equal(isSelf({ id: 1 }, null), false);
  assert.equal(activeLabel({ is_active: true }), "Активний");
  assert.equal(activeLabel({ is_active: false }), "Деактивований");
});
