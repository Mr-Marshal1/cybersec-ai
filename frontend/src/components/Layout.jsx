import { useAuth } from "../auth/AuthContext.jsx";
import { roleLabel } from "../auth/roles.js";
import { navItemsFor } from "../routes.js";
import { NavLink, useNavigate } from "../router/Router.jsx";

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <span className="brand">Cybersecurity&nbsp;AI</span>
          <nav className="nav" aria-label="Основна навігація">
            {navItemsFor(user).map((item) => (
              <NavLink key={item.id} to={item.path} className="nav-link">
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="userbox">
            <span className="user-name" title={user.email}>
              {user.full_name}
            </span>
            <span className={`badge badge-${user.role}`}>{roleLabel(user.role)}</span>
            <button type="button" className="btn btn-ghost" onClick={handleLogout}>
              Вийти
            </button>
          </div>
        </div>
      </header>
      <main className="content">{children}</main>
    </div>
  );
}
