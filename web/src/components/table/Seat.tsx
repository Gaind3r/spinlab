import { HandCards } from '../Cards'
import type { TableSeat } from '../../tableTypes'
import { bbChips, bbTxt, resultLabel } from './replay'

export interface SeatProps {
  seat: TableSeat
  bb: number | null
  /** Centre du siège en % de la zone de table. */
  x: number
  y: number
  /** Mot d'action éphémère (« Relance 2 BB ») affiché sur la plaque ; la clé relance l'animation. */
  say?: { text: string; key: string; kind?: 'fold' | 'passive' | 'aggressive' | 'allin' | 'post' } | null
  /** Image de fin : résultat en jetons (ou BB si pas de niveau). */
  result?: number
  reveal?: boolean
  /** Côté où poser le jeton du donneur quand ce siège a le bouton. */
  dealerSide?: 'left' | 'right'
}

/** Un siège : cartes, plaque nom + tapis, position, badges (TAPIS, couché), jeton du donneur, résultat à la fin. */
export function Seat({ seat, bb, x, y, say, result, reveal, dealerSide = 'right' }: SeatProps) {
  const cls = ['pt-seat', seat.is_hero ? 'hero' : '', seat.folded ? 'folded' : '', seat.to_act ? 'acting' : ''].filter(Boolean).join(' ')
  const showCards = !seat.folded && (seat.is_hero || !!seat.cards)
  return (
    <div className={cls} style={{ left: `${x}%`, top: `${y}%` }} aria-label={`${seat.name}, ${seat.position}, ${bbTxt(seat.stack_bb, 1)}${seat.folded ? ', couché' : ''}${seat.allin ? ', à tapis' : ''}`}>
      <div className="pt-cards">
        {seat.folded ? null : showCards ? (
          <span key={seat.cards ?? 'x'} className={!seat.is_hero && reveal ? 'pt-reveal' : undefined}>
            <HandCards cards={seat.cards} size={seat.is_hero ? 'lg' : 'md'} />
          </span>
        ) : (
          <HandCards cards={null} size="md" hidden />
        )}
      </div>
      <div className="pt-plate">
        <span className="pt-pos">{seat.position}</span>
        {seat.folded ? (
          <span className="pt-badge folded">COUCHÉ</span>
        ) : seat.allin ? (
          <span className="pt-badge">TAPIS</span>
        ) : result !== undefined && result !== 0 ? (
          <span className={`pt-badge ${result > 0 ? 'win' : 'loss'}`}>{result > 0 ? 'GAGNE' : 'PERD'}</span>
        ) : null}
        <div className="pt-name" title={seat.name}>
          {seat.name}
        </div>
        <div className="pt-stack" title="tapis restant">
          {seat.stack_bb <= 0 && !seat.folded ? 'tapis engagé' : bbChips(seat.stack_bb, bb, 1)}
        </div>
        {seat.tag && !seat.is_hero && (
          <div className={`pt-tag ${seat.tag.type}`} title={`étiquette d'adversaire : ${seat.tag.label}${seat.tag.sub ? ` (${seat.tag.sub})` : ''}`}>
            {seat.tag.label}
            {seat.tag.sub ? <span className="pt-tag-sub"> · {seat.tag.sub}</span> : null}
          </div>
        )}
        {result !== undefined && (
          <div className={`pt-result ${result > 0 ? 'win' : result < 0 ? 'loss' : ''}`} title="résultat de la main">
            {resultLabel(result, bb)}
          </div>
        )}
        {say && (
          <span key={say.key} className={`pt-say ${say.kind ?? ''}`} aria-hidden="true">
            {say.text}
          </span>
        )}
      </div>
      {seat.is_button && (
        <span className={`pt-dealer ${dealerSide}`} title="bouton (donneur)">
          D
        </span>
      )}
    </div>
  )
}
