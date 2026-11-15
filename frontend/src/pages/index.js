// Відповідність id маршруту (routes.js) і компонента сторінки.
// У частинах 12.2–12.5 заглушки PlaceholderPage замінюються справжніми сторінками.
import HomePage from "./HomePage.jsx";
import CheckPage from "./CheckPage.jsx";
import PlaceholderPage from "./PlaceholderPage.jsx";

export const PAGES = {
  home: HomePage,
  check: CheckPage,
  alerts: PlaceholderPage,
  alert: PlaceholderPage,
  metrics: PlaceholderPage,
  traffic: PlaceholderPage,
  thresholds: PlaceholderPage,
  audit: PlaceholderPage,
  users: PlaceholderPage,
};
