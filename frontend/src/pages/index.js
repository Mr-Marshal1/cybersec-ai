// Відповідність id маршруту (routes.js) і компонента сторінки.
import HomePage from "./HomePage.jsx";
import CheckPage from "./CheckPage.jsx";
import AlertDetailPage from "./alerts/AlertDetailPage.jsx";
import AlertsPage from "./alerts/AlertsPage.jsx";
import AuditPage from "./audit/AuditPage.jsx";
import MetricsPage from "./metrics/MetricsPage.jsx";
import ThresholdsPage from "./thresholds/ThresholdsPage.jsx";
import TrafficPage from "./traffic/TrafficPage.jsx";
import UsersPage from "./users/UsersPage.jsx";

export const PAGES = {
  home: HomePage,
  check: CheckPage,
  alerts: AlertsPage,
  alert: AlertDetailPage,
  metrics: MetricsPage,
  traffic: TrafficPage,
  thresholds: ThresholdsPage,
  audit: AuditPage,
  users: UsersPage,
};
