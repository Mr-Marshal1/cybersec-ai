// Відповідність id маршруту (routes.js) і компонента сторінки.
// У частинах 12.4–12.5 заглушки PlaceholderPage замінюються справжніми сторінками.
import HomePage from "./HomePage.jsx";
import CheckPage from "./CheckPage.jsx";
import AlertDetailPage from "./alerts/AlertDetailPage.jsx";
import AlertsPage from "./alerts/AlertsPage.jsx";
import PlaceholderPage from "./PlaceholderPage.jsx";

export const PAGES = {
  home: HomePage,
  check: CheckPage,
  alerts: AlertsPage,
  alert: AlertDetailPage,
  metrics: PlaceholderPage,
  traffic: PlaceholderPage,
  thresholds: PlaceholderPage,
  audit: PlaceholderPage,
  users: PlaceholderPage,
};
