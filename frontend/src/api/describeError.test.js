import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "./client.js";
import { describeError } from "./describeError.js";

test("describeError: 422 з переліком полів показує їхні повідомлення без технічного префікса, без дублікатів", () => {
  const error = new ApiError({ status: 422, code: "validation_error", message: "Некоректні вхідні дані", details: [
    { loc: ["body"], msg: "Value error, Нижній поріг (low) має бути меншим за верхній (high)", type: "value_error" },
    { loc: ["body", "x"], msg: "Value error, Нижній поріг (low) має бути меншим за верхній (high)", type: "value_error" },
    { loc: ["body", "password"], msg: "String should have at least 8 characters", type: "string_too_short" },
  ] });
  assert.equal(
    describeError(error),
    "Нижній поріг (low) має бути меншим за верхній (high) String should have at least 8 characters",
  );
});

test("describeError: інші помилки — повідомлення backend; без деталей 422 — загальне; невідомий об'єкт — запасний текст", () => {
  assert.equal(describeError(new ApiError({ status: 409, code: "conflict", message: "Користувач з таким email уже існує" })), "Користувач з таким email уже існує");
  assert.equal(describeError(new ApiError({ status: 422, code: "validation_error", message: "Некоректні вхідні дані", details: [] })), "Некоректні вхідні дані");
  assert.equal(describeError(undefined), "Сталася помилка. Спробуйте ще раз.");
});
