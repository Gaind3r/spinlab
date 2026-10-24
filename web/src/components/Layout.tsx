import { NavLink, Outlet } from 'react-router-dom'

const NAV: { to: string; label: string }[] = [
  { to: '/', label: 'Tableau de bord' },
  { to: '/bilan', label: 'Bilan' },
  { to: '/parties', label: 'Parties' },
  { to: '/fuites', label: 'Fuites' },
  { to: '/entraineur', label: 'Entraîneur' },
  { to: '/progression', label: 'Progression' },
  { to: '/seance', label: 'Séance' },
  { to: '/hebdo', label: 'Hebdo' },
  { to: '/regs', label: 'Vu par les regs' },
  { to: '/a-propos', label: 'À propos' },
]

export function Layout() {
  return (
    <div className="shell">
      <header className="topbar">
        <NavLink to="/" className="brand" end>
          <span className="brand-mark" aria-hidden="true">
            ♠
          </span>
          SpinLab
        </NavLink>
        <nav className="nav" aria-label="Écrans">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === '/'} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
              {n.label}
            </NavLink>
          ))}
        </nav>
        <span className="topbar-right" title="SpinLab ne lit rien pendant le jeu : il sert avant et après la séance.">
          <span className="ribbon-dot" aria-hidden="true" /> hors séance seulement
        </span>
      </header>
      <main className="main">
        <Outlet />
      </main>
      <footer className="footer">
        Application personnelle, hors ligne, sans IA · <strong>jamais pendant une séance</strong>.
      </footer>
    </div>
  )
}
