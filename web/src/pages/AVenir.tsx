import { Link } from 'react-router-dom'

/* Depuis M5–M7, tous les écrans de la section 7 sont servis : il ne reste ici que la page introuvable. */

export function Introuvable() {
  return (
    <div className="page">
      <h1>Page introuvable</h1>
      <p className="lead">
        Cette adresse ne correspond à aucun écran. Retour au <Link to="/">tableau de bord</Link>.
      </p>
    </div>
  )
}
