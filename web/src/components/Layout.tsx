import { NavLink, Outlet } from 'react-router-dom'

const NAV: { to: string; label: string; soon?: boolean }[] = [
  { to: '/', label: 'Tableau de bord' },
  { to: '/bilan', label: 'Bilan' },
  { to: '/parties', label: 'Parties' },
  { to: '/fuites', label: 'Fuites et forces' },
  { to: '/entraineur', label: 'Entraîneur', soon: true },
  { to: '/progression', label: 'Progression', soon: true },
  { to: '/seance', label: 'Séance', soon: true },
  { to: '/hebdo', label: 'Hebdo', soon: true },
  { to: '/regs', label: 'Vu par les regs', soon: true },
  { to: '/a-propos', label: 'À propos' },
]

export function Layout() {
  return (
    <div className="shell">
      <header className="topbar">
        <NavLink to="/" className="brand" end>
          <span className="brand-mark">S</span> SpinLab
        </NavLink>
        <nav className="nav" aria-label="Écrans">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === '/'} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}${n.soon ? ' soon' : ''}`}>
              {n.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="main">
        <Outlet />
      </main>
      <footer className="footer">
        Application personnelle, hors ligne, sans IA. <strong>Jamais pendant une séance</strong> : SpinLab sert avant et après le jeu.
      </footer>
    </div>
  )
}
