// Текст помилки для користувача. Для 422 backend повертає перелік полів (details), тому показуємо їхні повідомлення,
// а не лише загальне «Некоректні вхідні дані».
export function describeError(error) {
  if (error?.status === 422 && Array.isArray(error.details) && error.details.length > 0) {
    const messages = error.details
      .map((item) => String(item?.msg ?? "").replace(/^Value error, /, "").trim())
      .filter(Boolean);
    if (messages.length > 0) return [...new Set(messages)].join(" ");
  }
  return error?.message ?? "Сталася помилка. Спробуйте ще раз.";
}
