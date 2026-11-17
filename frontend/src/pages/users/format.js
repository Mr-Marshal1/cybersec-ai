// Чиста логіка сторінки «Користувачі»: перевірка форми створення, тіла запитів, оновлення списку.
import { ROLES, roleLabel } from "../../auth/roles.js";

export const NAME_MAX = 255;
export const EMAIL_MAX = 255;
export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 128;

// Порядок за рівнем прав
export const ROLE_OPTIONS = [ROLES.ADMIN, ROLES.ANALYST, ROLES.USER].map((role) => [role, roleLabel(role)]);

export const EMPTY_FORM = { email: "", full_name: "", password: "", role: ROLES.USER };

// Грубий формат «щось@домен.зона»: остаточну перевірку робить backend
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Перевірка форми до надсилання (ті самі межі, що в backend UserCreate).
 * Повертає об'єкт помилок за полями; порожній об'єкт = форма коректна.
 */
export function validateNewUser(form) {
  const errors = {};
  const email = form.email.trim();
  const name = form.full_name.trim();
  if (!email) errors.email = "Вкажіть email.";
  else if (email.length > EMAIL_MAX || !EMAIL_PATTERN.test(email)) errors.email = "Вкажіть коректний email, наприклад name@example.com.";
  if (!name) errors.full_name = "Вкажіть ім'я.";
  else if (name.length > NAME_MAX) errors.full_name = `Ім'я задовге: максимум ${NAME_MAX} символів.`;
  if (form.password.length < PASSWORD_MIN) errors.password = `Пароль має містити щонайменше ${PASSWORD_MIN} символів.`;
  else if (form.password.length > PASSWORD_MAX) errors.password = `Пароль задовгий: максимум ${PASSWORD_MAX} символів.`;
  if (!ROLE_OPTIONS.some(([role]) => role === form.role)) errors.role = "Оберіть роль.";
  return errors;
}

// Пароль надсилається без змін (пробіли в ньому можуть бути навмисними), решта полів без крайніх пробілів
export function newUserBody(form) {
  return {
    email: form.email.trim(),
    full_name: form.full_name.trim(),
    password: form.password,
    role: form.role,
  };
}

// Замінює користувача зі списку на оновленого за id; порядок і решта записів не змінюються
export function replaceUser(users, updated) {
  return users.map((user) => (user.id === updated.id ? updated : user));
}

// Додає нового користувача в кінець (список відсортовано за id)
export function appendUser(users, created) {
  return users.some((user) => user.id === created.id) ? replaceUser(users, created) : [...users, created];
}

// Власний обліковий запис змінювати не можна: backend забороняє адміністратору знижувати себе й деактивувати
export const isSelf = (user, me) => Boolean(me) && user.id === me.id;

export const activeLabel = (user) => (user.is_active ? "Активний" : "Деактивований");
