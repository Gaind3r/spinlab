import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Dashboard } from './pages/Dashboard'
import { BilanPage } from './pages/Bilan'
import { PartiesPage } from './pages/Parties'
import { PartiePage } from './pages/Partie'
import { ReplayerPage } from './pages/Replayer'
import { AProposPage } from './pages/APropos'
import { FuitesPage } from './pages/Fuites'
import { EntraineurPage } from './pages/Entraineur'
import { ProgressionPage } from './pages/Progression'
import { SeancePage } from './pages/Seance'
import { HebdoPage } from './pages/Hebdo'
import { RegsPage } from './pages/Regs'
import { Introuvable } from './pages/AVenir'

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
        <Route path="/entraineur" element={<EntraineurPage />} />
        <Route path="/progression" element={<ProgressionPage />} />
        <Route path="/seance" element={<SeancePage />} />
        <Route path="/hebdo" element={<HebdoPage />} />
        <Route path="/regs" element={<RegsPage />} />
        <Route path="/a-propos" element={<AProposPage />} />
        <Route path="*" element={<Introuvable />} />
      </Route>
    </Routes>
  )
}
