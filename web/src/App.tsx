import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Dashboard } from './pages/Dashboard'
import { BilanPage } from './pages/Bilan'
import { PartiesPage } from './pages/Parties'
import { PartiePage } from './pages/Partie'
import { ReplayerPage } from './pages/Replayer'
import { AProposPage } from './pages/APropos'
import { FuitesPage } from './pages/Fuites'
import { Entraineur, Progression, Seance, Hebdo, Regs, Introuvable } from './pages/AVenir'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/bilan" element={<BilanPage />} />
        <Route path="/parties" element={<PartiesPage />} />
        <Route path="/parties/:id" element={<PartiePage />} />
        <Route path="/main/:handId" element={<ReplayerPage />} />
        <Route path="/fuites" element={<FuitesPage />} />
        <Route path="/entraineur" element={<Entraineur />} />
        <Route path="/progression" element={<Progression />} />
        <Route path="/seance" element={<Seance />} />
        <Route path="/hebdo" element={<Hebdo />} />
        <Route path="/regs" element={<Regs />} />
        <Route path="/a-propos" element={<AProposPage />} />
        <Route path="*" element={<Introuvable />} />
      </Route>
    </Routes>
  )
}
