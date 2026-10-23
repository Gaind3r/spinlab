# NOTES_WEB — journal du frontend (`web/`)

Même format que `NOTES.md` : fait / reste / décisions. Le cahier des charges fait foi ; ce qui n'y est pas est décidé
« au plus raisonnable » et consigné ici.

## Socle (23/10/2026)

**Fait**
- Projet Vite 6 + React 18.3 + TypeScript 5.9 strict (`noUncheckedIndexedAccess`), React Router 6.30. Scripts `dev`
  (5173, relais `/api` → 127.0.0.1:8765), `build` (tsc + vite), `preview`, `typecheck`. `npm run build` passe sans erreur.
- Routes : `/`, `/bilan`, `/parties`, `/parties/:id`, `/main/:handId`, `/a-propos` servies par l'API ; `/fuites`,
  `/entraineur`, `/progression`, `/seance`, `/hebdo`, `/regs` en gabarit « disponible au prochain jalon » (texte tiré de
  la section 7) ; `*` → page introuvable.
- Design system minimal `src/styles.css` (variables de couleurs, tuiles, tableau, badges, info-bulles, cartes 4 couleurs,
  table de replayer) ; composants `Tile`, `Tiles`, `Section`, `Reserved`, `Placeholder`, `Badge` (fiabilité), `Pct`,
  `BB`, `Term`, `Signed`, `Notice`, `ErrorBox`, `Loading`, `Card`, `CardBack`, `Board`, `HandCards`, `Bars` (SVG
  inline), `DecisionPanel`, `Layout`.
- `src/api.ts` (client + types de toutes les routes, `ApiError` avec le `detail` FastAPI), `src/format.ts` (nombres à
  la française via `Intl`, BB (jetons), fourchettes, euros, dates Paris, Wilson, fiabilité), `src/lexique.ts`.
- Vérifié avec l'API réelle (868 tournois) et Chromium/Playwright : les 14 routes se rendent, aucune erreur ni
  avertissement console (hors le 404 volontaire d'un import vers un chemin inexistant), navigation liste → partie →
  main, clavier ← → / Home / End dans le replayer, info-bulle au survol, bilan vide (`games: 0`), mains à 2, 3 et
  6 joueurs (freeroll), tapis avec side pot (2 couches), tapis préflop avec tirage complet.

**Décisions**
- **Pas de bibliothèque d'UI ni de graphiques** : CSS maison, barres en SVG inline (`Bars.tsx`). Palette : fond clair,
  accent bleu-ardoise sobre, vert/rouge réservés aux gains/pertes, gris pour « peu fiable ». Les textes restent en
  couleur de texte ; seules les valeurs signées et les barres portent le vert/rouge.
- **Filtres dans l'URL** (`?since=&until=&stake=&method=&w_mode=&offset=`) : liens partageables, bouton « retour »
  cohérent. Les dates sont saisies au format de l'API (`JJ/MM`, `JJ/MM/AAAA`, `JJ/MM HHhMM`, heure de Paris) et
  envoyées telles quelles ; validation locale par expression régulière, bouton « Appliquer » pour éviter un appel
  par frappe (les listes déroulantes s'appliquent tout de suite).
- **Décomposition des euros** : `réel = mérité (corrigé) + tapis + multiplicateurs + cartes` — c'est l'égalité exacte
  renvoyée par l'API (`merit_corrected_eur + allin_luck_eur + multiplier_luck_eur + cards_luck_eur = real_eur`). Le
  « mérité » affiché en grand est donc `merit_corrected_eur` ; `merit_eur` (cartes comprises) est en sous-titre.
- **Repères d'échantillon** : l'API donne `[[300, "rien"], [500, "début"], …]`. On affiche le repère dépassé et le
  suivant (« 332 parties : repère « rien » (300) dépassé ; « début » à 500 parties, pas encore atteint ») plutôt
  qu'un seul libellé, pour ne pas surinterpréter 332 parties.
- **P(> +38) et P(> +55)** viennent du bootstrap : ce ne sont pas des proportions d'un effectif, donc pas d'intervalle
  de Wilson ; on écrit « bootstrap sur n parties ». Les vrais pourcentages d'effectif (victoires, tapis gagnés)
  passent par `<Pct>` qui calcule Wilson à 95 % si l'API ne fournit pas l'intervalle.
- **σ** : le rappel « avec σ ≈ 430, le CEV d'une séance ne prouve rien » est chiffré avec le σ mesuré de la période
  (`cev_sd`) : ±1,96 σ/√n pour 20 parties, pour n, pour 1 000 (arithmétique annexe A, pas une génération).
- **Zones et positions** : ordre fixe (3J préflop, 3J postflop, limpé, HU préflop, HU postflop ; BTN, SB 3J, BB 3J,
  SB HU, BB HU). L'API ne donne pas d'effectif par zone : pas de `n` sur ces barres pour l'instant.
- **Liste des parties** : 100 par page (`limit`/`offset`), tri de l'API (plus récentes d'abord). Colonne CEV selon la
  méthode choisie (`cev_hero_called` par défaut). Drapeaux : « coupée » (`truncated`), « hors totaux » (`excluded`),
  « sans résumé » (`!has_summary`) ; la raison d'exclusion est en info-bulle et en bandeau sur la page de la partie.
- **Page d'une partie** : le CEV de la partie est `hero_result_chips − Σ luck_hero_called` (même formule que l'API
  pour la liste). Résultat et chance des mains en BB du niveau joué.
- **Chance des tapis** : encart sur `luck.hero_called` (rue, équité, attendu vs réel en BB et jetons, couches si side
  pot) ; si `last_action` diffère (rue ou attendu à plus de 0,5 jeton), une ligne la donne aussi. Les deux méthodes
  restent nommées.
- **Import** : champ chemin + POST ; 423 (séance en cours) affiché en avertissement et non en erreur ; 404 (chemin
  introuvable) en erreur ; journal affiché tel quel ; l'état de la base est rechargé après un import réussi.
- Lexique : les 20 termes de l'annexe B plus quelques termes d'affichage (point mort, tapis, équité, mérité,
  multiplicateur, abattage, σ), marqués comme tels dans `lexique.ts`.
- Format des nombres : `Intl.NumberFormat('fr-FR')` (espace fine insécable, virgule, signe moins typographique),
  signe explicite pour les écarts (`+36`, `−4`), espace insécable avant `%`, `€`, `BB`.
- React Router : drapeaux `v7_startTransition` et `v7_relativeSplatPath` activés pour supprimer les avertissements.

## M4 — décisions, pré-décision, fuites (23/10/2026)

**Fait**
- `api.ts` : types et routes `decisions(handId)` (`/api/hands/{id}/decisions`), `leaks`, `audit`, `drift`, `theme`,
  `trainerFromSpot` (POST `/api/trainer/items/from-spot`). `HandDetail.spots/verdicts` restent vides côté API : les
  décisions viennent de la route dédiée.
- `decisionText.ts` : tables françaises fixes (options, verdicts, types d'adversaire, sous-étiquettes, preuves de
  typage par `marker`, nœuds `node_key`, rues, tailles), `handIdx()` (numéro de main lu dans l'identifiant),
  `leakTrend()`.
- `DecisionPanel` réécrit : verdict coloré (erreur rouge, manque orange, bonne/très bonne vert, neutre / cas limite /
  non évaluable gris), action jouée vs meilleure option avec EV, écart, coût contre la vraie main, hypothèse
  d'adversaire, confiance, `n` avec badge de fiabilité, alternative sous l'équilibre, règles (badges R1…R9),
  **garde-fou** (`slots.guardrail` + `guardrail_text`) en bandeau, notes ; **table des EV** (option, EV, équité,
  folds obtenus / nécessaires, n, prior) avec deux onglets population / équilibre, ligne jouée et meilleure
  marquées, source de la fréquence en info-bulle ; `explanation_text` tel quel (`white-space: pre-wrap`) ;
  **adversaire** : étiquette (récréatif / régulier / inconnu), sous-étiquettes en français, confiance du classement,
  trois preuves en français avec lien vers la main ; boutons « Ajouter à l'entraînement » / « Cas limite » actifs ;
  bouton « Mode pré-décision ».
- **Replayer pas à pas** : une étape par action volontaire (les blindes forment la première étape, l'abattage la
  dernière) ; ← → / Home / End ; **N** = prochaine décision du héros ; boutons de rue = sauts ; journal de la rue
  avec l'action courante surlignée et le verdict en badge cliquable sur chaque action du héros ; liste « Décisions
  de la main » cliquable ; le panneau montre la décision de l'étape courante, sinon la dernière décision passée.
- **Mode pré-décision** : la main s'arrête avant chaque décision du héros (état d'avant l'action, sur la rue de la
  décision, journal « à toi de jouer… ») ; réponse au clavier F / C / R / A ou par boutons (les touches sans option
  dans le spot sont désactivées et un message le dit) ; Échap passe ; puis révélation : « Ta réponse : X (EV) ·
  meilleure : Y (EV) · EV perdue » et le verdict complet ; compteur de séance en bandeau (décisions, EV perdue
  cumulée, nombre de fois la meilleure option) avec remise à zéro.
- **Écran Fuites et forces** (`/fuites`) : filtres cave / période (URL) ; thème de la semaine en tête (libellé, coût
  par 100 parties, n, fréquence, raison, 3 exemples → replayer) ; deux colonnes « ce qui coûte » (libellé, jetons/100,
  n + badge, fréquence, tendance 4 semaines avec flèche, erreurs / manques, coût contre les vraies mains, exemples)
  et « ce qui rapporte » (nœud traduit, jetons/100, n) ; « manques à gagner » ; **audit de range** (nœud, fréquence
  avec n et IC de l'API, cible, drapeau coloré, source, détail par classe de main en dépliant).
- **Bilan** : sections « Fuites » (top 5 + thème), « Erreurs classées » (10 exemples les plus coûteux, lien replayer),
  « Audit de range » (drapeaux seulement), sur les mêmes filtres ; liens vers `/fuites` avec les filtres.
- **Tableau de bord** : tuiles « Thème de la semaine » (`/api/theme`, sinon le thème de `/api/leaks`) et « Dérive de
  population » (cave la plus jouée, comptée via `/api/tournaments?limit=1&stake=…`, puis `/api/population/drift`).
- Vérifié (Chromium/Playwright, API avec 23 834 spots) : navigation par N et par liste, question au clavier,
  refus d'une touche sans option, EV perdue calculée depuis `ev_table` population, compteur conservé d'une main à
  l'autre, boutons entraînement (items n° 1 et 2 créés), garde-fou R1 affiché, fuites / bilan / tableau de bord sans
  erreur console ; `npm run build` sans erreur TypeScript.

**Décisions**
- **Correspondance des touches** : F → `fold` ; C → `call` si `to_call_bb > 0` sinon `check` (repli sur l'autre si
  absent) ; R → la meilleure EV parmi `bet_small/bet_medium/bet_big/raise/iso/minraise/3bet/checkraise/donk` ; A →
  `shove`. EV perdue = max(0, EV meilleure − EV choisie), hypothèse population. Une touche sans option n'est pas
  comptée.
- **Compteur de séance** dans `sessionStorage` (survit au passage d'une main à l'autre, pas à la fermeture de
  l'onglet) ; le mode pré-décision y est aussi mémorisé. Aucune écriture serveur : la route POST viendra avec
  l'entraîneur (M5).
- **Pas de lecture anticipée** en pré-décision : la liste des décisions affiche « à jouer » sans verdict ni écart tant
  qu'une décision n'est pas répondue ; le journal ne montre que les actions déjà jouées.
- Dans la liste des décisions, l'écart en BB n'est affiché que pour erreur / manque à gagner / cas limite (un verdict
  « bonne décision » avec un écart positif est une notion de marge de sécurité, le panneau complet le détaille).
- `cost_vs_actual_chips` est affiché en BB (c'est son unité réelle malgré le nom) ; `size_taken_pct_pot` n'est pas
  réaffiché (l'explication le contient).
- Preuves de typage : `evidence_json` de l'API est un dict `{hands, effective_label, evidence:[…]}` ; les
  `sublabels` arrivent découpés sur la virgule d'un JSON (`["limper"`, ` "station"]`) → nettoyage côté web
  (`cleanSublabels`). Les preuves sont traduites par `marker` (table fixe) ; un marker inconnu s'affiche brut.
- Tendance 4 semaines : l'API renvoie `trend_4w` (jetons/100 sur 4 semaines) mais `prev_n` vaut 0 partout pour
  l'instant → flèche « → » et texte « pas assez d'historique » ; ↗ / ↘ dès qu'un historique existe (écart > 10
  jetons/100 entre les 4 semaines et la période).
- « Erreurs classées » du bilan : l'API ne donne que 3 exemples par famille ; le classement couvre donc les familles
  les plus coûteuses, pas chaque décision (dit sous le tableau). Les exemples sont dédoublonnés par `spot_id`.
- Effectif par zone / position dans le bilan : non dérivable côté web (ni l'API bilan ni les tournois ne le donnent)
  → laissé tel quel.
- Pas de `n`/Wilson sur la confiance du classement d'adversaire (sortie d'un classifieur, pas une proportion).

**Bug API constaté puis corrigé en amont (hors `web/`)**
- Pendant ce jalon, `GET /api/hands/{id}/decisions` répondait **500** pour toute main (`json.loads(evidence_json)[:6]`
  sur un dict). L'API a été corrigée depuis par l'autre agent : le dict `{hands, effective_label, stake, memory,
  evidence:[…]}` est **aplati** en pseudo-preuves (`{"marker": "hands", "detail": 3}`, …) suivies des deux premières
  vraies preuves. Côté web, `realEvidence()` ne garde que les éléments qui ont un `hand_id` et un marqueur de jeu ;
  `handIdx()` tolère un identifiant absent (c'est ce qui faisait planter le panneau sur ces pseudo-éléments).
  Conséquence : au plus 2 preuves par adversaire tant que l'API garde `[:6]` sur la liste aplatie.
- `sublabels` arrive encore découpé sur la virgule d'un JSON (`["limper"`, ` "station"]`) : nettoyé côté web
  (`cleanSublabels`) ; `json.loads` côté API serait plus juste.
- Le frontend a d'abord été vérifié contre une copie de test de l'API (scratchpad, une seule route corrigée), puis
  contre l'API réelle une fois corrigée.

**Reste**
- Persistance serveur des réponses de pré-décision (route POST à venir) ; entraîneur (`/api/trainer/session`,
  `/answer`, `/stats`, `/transfer`, `/curriculum` existent déjà côté API) ; paliers (`/api/ladder`, `/simulate`) ;
  sections « Règles », « Tilt », « Ce qui a changé », « CEV glissant » du bilan.
