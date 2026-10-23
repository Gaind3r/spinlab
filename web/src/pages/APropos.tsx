import { api } from '../api'
import { useApi } from '../useApi'
import { ErrorBox, Loading, Notice, Section } from '../components/ui'

export function AProposPage() {
  const { data, error, loading, reload } = useApi(() => api.about(), [])
  return (
    <div className="page">
      <h1>À propos</h1>
      <p className="lead">SpinLab est une application personnelle, hors ligne, sans IA à l'exécution : tout ce qui s'affiche est calculé sur tes mains et traçable.</p>
      {loading && <Loading />}
      {error && <ErrorBox error={error} retry={reload} />}
      {data && (
        <>
          <Notice tone="warn">
            <strong>Jamais pendant le jeu.</strong> {data.never_during_play}
          </Notice>
          <Section title="Ce que le logiciel ne pourra pas faire">
            <ul className="plain-list">
              {data.limits.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          </Section>
          <Section title="Ce que le logiciel ne remplace pas">
            <ul className="plain-list">
              {data.not_replaced.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          </Section>
          <Section title="Attribution">
            <ul className="plain-list">
              {data.attribution.map((l) => (
                <li key={l}>{l}</li>
              ))}
              <li>
                Les grilles de tapis du bouton à 3 joueurs viennent de <strong>RangeMyHand</strong> (
                <a href="https://www.rangemyhand.com" target="_blank" rel="noreferrer">
                  rangemyhand.com
                </a>
                , dépôt <code>hasuwini77/push-fold-ranges</code>), publiées sous licence CC BY 4.0. Elles sont importées telles quelles et étiquetées dans{' '}
                <code>knowledge/</code>.
              </li>
            </ul>
          </Section>
          <Section title="Comment les chiffres sont faits">
            <ul className="plain-list">
              <li>Chaque pourcentage est accompagné de son effectif et de son intervalle (Wilson, 95 %).</li>
              <li>Chaque CEV est accompagné de sa fourchette à 95 % (bootstrap sur tes parties) et de la méthode de chance des tapis utilisée.</li>
              <li>Les explications sont des gabarits remplis de chiffres calculés ; aucun texte n'est généré par un modèle de langage.</li>
            </ul>
          </Section>
        </>
      )}
    </div>
  )
}
