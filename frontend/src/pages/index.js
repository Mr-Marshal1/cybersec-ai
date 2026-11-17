// Відповідність id маршруту (routes.js) і компонента сторінки.
// У частині 12.5б заглушки PlaceholderPage замінюються справжніми сторінками.
import HomePage from "./HomePage.jsx";
import CheckPage from "./CheckPage.jsx";
import AlertDetailPage from "./alerts/AlertDetailPage.jsx";
import AlertsPage from "./alerts/AlertsPage.jsx";
import AuditPage from "./audit/AuditPage.jsx";
import MetricsPage from "./metrics/MetricsPage.jsx";
import ThresholdsPage from "./thresholds/ThresholdsPage.jsx";
import UsersPage from "./users/UsersPage.jsx";
import PlaceholderPage from "./PlaceholderPage.jsx";

export const PAGES = {
  home: HomePage,
  check: CheckPage,
  alerts: AlertsPage,
  alert: AlertDetailPage,
  metrics: MetricsPage,
  traffic: PlaceholderPage,
  thresholds: ThresholdsPage,
  audit: AuditPage,
  users: UsersPage,
};
