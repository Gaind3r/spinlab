/**
 * Cartes en quatre couleurs : ♠ noir, ♥ rouge, ♦ bleu, ♣ vert. Code Winamax : `Ah`, `Td`, `9c`, `2s`.
 */

type Suit = 's' | 'h' | 'd' | 'c'

const SUIT_GLYPH: Record<Suit, string> = { s: '♠', h: '♥', d: '♦', c: '♣' }
const SUIT_NAME: Record<Suit, string> = { s: 'pique', h: 'cœur', d: 'carreau', c: 'trèfle' }
const RANK_NAME: Record<string, string> = {
  A: 'as', K: 'roi', Q: 'dame', J: 'valet', T: 'dix', '9': 'neuf', '8': 'huit', '7': 'sept', '6': 'six', '5': 'cinq', '4': 'quatre', '3': 'trois', '2': 'deux',
}

const SYMBOL_SUIT: Record<string, Suit> = { '♠': 's', '♥': 'h', '♦': 'd', '♣': 'c' }

/** Accepte `Ah` (Winamax) comme `A♥` (items d'entraînement) ; `10` est lu comme `T`. */
export function parseCard(code: string): { rank: string; suit: Suit } | null {
  const c = code.trim().replace(/^10/, 'T')
  if (c.length !== 2) return null
  const rank = c[0]!.toUpperCase()
  const raw = c[1]!
  const suit = (SYMBOL_SUIT[raw] ?? raw.toLowerCase()) as Suit
  if (!(rank in RANK_NAME) || !(suit in SUIT_GLYPH)) return null
  return { rank, suit }
}

/** « Ah Kd » → ['Ah', 'Kd'] ; tolère les tableaux déjà découpés et les chaînes vides. */
export function splitCards(cards: string | string[] | null | undefined): string[] {
  if (!cards) return []
  if (Array.isArray(cards)) return cards.filter(Boolean)
  return cards.split(/[\s,]+/).filter(Boolean)
}

export function Card({ code, size = 'md' }: { code: string; size?: 'sm' | 'md' | 'lg' }) {
  const p = parseCard(code)
  if (!p) return <span className={`card card-${size} card-unknown`}>?</span>
  const label = `${RANK_NAME[p.rank]} de ${SUIT_NAME[p.suit]}`
  return (
    <span className={`card card-${size} suit-${p.suit}`} role="img" aria-label={label} title={label}>
      <span className="card-rank">{p.rank === 'T' ? '10' : p.rank}</span>
      <span className="card-suit">{SUIT_GLYPH[p.suit]}</span>
    </span>
  )
}

/** Dos de carte (cartes adverses non montrées). */
export function CardBack({ size = 'md' }: { size?: 'sm' | 'md' | 'lg' }) {
  return <span className={`card card-${size} card-back`} role="img" aria-label="carte cachée" />
}

/** Tableau (flop, turn, river). `shown` limite le nombre de cartes visibles (replayer) ; les autres sont des emplacements vides. */
export function Board({ cards, shown, size = 'md', placeholders = true }: { cards: string | string[] | null | undefined; shown?: number; size?: 'sm' | 'md' | 'lg'; placeholders?: boolean }) {
  const all = splitCards(cards)
  const n = shown === undefined ? all.length : Math.min(shown, all.length)
  const visible = all.slice(0, n)
  const empty = placeholders ? Math.max(0, 5 - visible.length) : 0
  if (visible.length === 0 && !placeholders) return <span className="muted">—</span>
  return (
    <span className="board" aria-label={visible.length ? `tableau : ${visible.join(' ')}` : 'pas de tableau'}>
      {visible.map((c, i) => (
        <Card key={`${c}-${i}`} code={c} size={size} />
      ))}
      {Array.from({ length: empty }, (_, i) => (
        <span key={`e${i}`} className={`card card-${size} card-slot`} />
      ))}
    </span>
  )
}

/** Cartes d'un joueur (2 cartes). */
export function HandCards({ cards, size = 'md', hidden = false }: { cards: string | string[] | null | undefined; size?: 'sm' | 'md' | 'lg'; hidden?: boolean }) {
  const all = splitCards(cards)
  if (hidden || all.length === 0) {
    return (
      <span className="hand-cards">
        <CardBack size={size} />
        <CardBack size={size} />
      </span>
    )
  }
  return (
    <span className="hand-cards" aria-label={`main : ${all.join(' ')}`}>
      {all.map((c, i) => (
        <Card key={`${c}-${i}`} code={c} size={size} />
      ))}
    </span>
  )
}
