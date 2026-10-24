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

**Reste (après M4)**
- Persistance serveur des réponses de pré-décision du replayer (le replayer calcule l'EV perdue en local ; l'entraîneur,
  lui, passe par `POST /api/trainer/answer`) ; sections « Règles », « Tilt », « Ce qui a changé », « CEV glissant » du
  bilan (les trois premières existent désormais sur `/seance` et `/hebdo`).

## M5–M7 — entraîneur, progression, séance, hebdo, vu par les regs (24/10/2026)

**Fait**
- `api.ts` : types et routes de toutes les routes restantes — entraîneur (`trainerSession`, `trainerAnswer`,
  `trainerStats`, `trainerTransfer`, `trainerCurriculum`), paliers (`ladder`, `settings`, `simulate`, `overdrive`,
  `regs`), coach (`coachWarmup`, `coachLogicCard`, `coachCooldown`, `coachCooldownSave`, `coachR8`, `coachTilt`,
  `coachSessions`), hebdo (`weekly`, `weeklyList`, `journal`, `journalAdd`, `journalDelete`, `journalTimeline`,
  `exportPack` en texte brut via `callText`). Les formes ont été relevées avec `curl` sur l'API réelle avant d'écrire
  les types ; les champs optionnels le sont parce qu'ils manquent parfois (`cev_ci95` absent dans le `ladder` du
  rapport hebdo, `changes` vide au premier rapport, `lines` absent de la simulation calculée à l'import).
- `trainerText.ts` : libellés fixes (sources, modes, catégories, types de drill, positions, types d'adversaire),
  touches → options, lecture du tirage RNG, résumé de séance (EV perdue d'abord) et note A–D aux bornes de
  `core/trainer/score.py` (A < 0,10 BB, B < 0,20, C < 0,40, D au-delà).
- `Cards.tsx` : `parseCard` accepte les symboles `♠♥♦♣` (les items d'entraînement arrivent en `7♥ 7♠`) et `10`.
  `ui.tsx` : `Hint` (info-bulle à texte libre, même rendu que `Term`) et `Progress` (barre 0–1 avec repère).
  `format.ts` : `todayParis()` (`AAAA-MM-JJ`) et `fmtClock()` (`mm:ss`).
- **Entraîneur** (`/entraineur`, onglets `?tab=seance|cursus|transfert`) : réglages (mode normal / pression /
  pré-décision, nombre de questions, niveau du cursus, tuiles du jour) ; séance normale un item à la fois (cartes 4
  couleurs, tableau, tapis par position avec « toi », tapis effectif et bande, position, action adverse, hypothèse
  d'adversaire, garde-fou, bloc RNG avec le tirage en grand et la phrase « tirage < seuil → action, sinon alternative »,
  options au clavier et par boutons, « Passer ») ; correction (bonne / mauvaise, **EV perdue en BB** en grand, option
  correcte, table d'EV avec écart à la meilleure, source de la réponse, hypothèse, note EV, liste d'ouverture,
  attribution RangeMyHand, prochaine révision SM-2, nœud traduit, explication de la main, lien replayer, question
  d'après-drill) ; mode pression par lots (bandeau lot / enjeu / série, chrono 8 s par spot avec barre, correction
  groupée à la fin du lot) ; fin de séance (EV perdue moyenne, note, bonnes réponses en secondaire, séries, temps
  moyen, les 5 questions les plus coûteuses, conseil du jour) ; cursus (5 niveaux, trois barres par niveau :
  bonnes réponses vs 90 %, EV perdue vs 0,20 BB, questions / 200 ; `status_fr` de l'API) ; transfert (nœuds traduits
  par `nodeKeyFr`, drill vs vraies mains, verdict en badge, filtre « déjà entraînés »).
- **Progression** (`/progression`) : tuiles palier / bankroll / suivant / prêt / CEV corrigé utilisé ; champ bankroll
  (`POST /api/settings` puis relecture de `/api/ladder`) ; critères avec barre, valeur, requis, reste, IC et n ;
  échelle des paliers ; tables par cave et par nombre de tables avec l'avertissement « CEV à N tables inférieur de X »
  ; repères de variance (± de l'API, 7 104 parties pour distinguer +40 de +50) ; simulateur (curseur CEV, départ,
  cave, objectif, trajectoires → P(objectif), médiane et quartiles, retour, faillite, inachevées, P par nombre de
  parties en barres, phrases `lines`) ; planificateur Overdrive (parties/jour, cave → statut, Miles, bonus, parties
  par déblocage, cashback, table des statuts, exemple officiel).
- **Séance** (`/seance`) : objectifs de process du jour (règles R8 de la config, dernière note, thème, conseil
  d'entraînement) ; échauffement cochable (étapes de l'API, « 10 questions de rappel » → `/entraineur?n=10`) ; carte
  « injection de logique » (affichage en grand, édition → `POST /api/coach/logic-card`) ; chrono de bloc 60/75/90 min
  avec pause forcée de 10 min et bouton **Tilt** (arrêt, pause 10 min, invite au cool-down) ; cool-down (champs du
  gabarit, date de Paris, note A/B/C → `POST /api/coach/cooldown`, derniers cool-downs) ; tableau des séances R8
  (note, infractions, bandeau « règles personnelles, pas de la science ») ; détecteurs de tilt dans un bloc séparé
  (chaque signal avec n, écart en points, z ; badge « réel » seulement quand l'API le dit ; rappel σ ≈ 430).
- **Hebdo** (`/hebdo?week=`) : sélecteur (dernière semaine complète, semaine en cours, semaines enregistrées, saisie
  `AAAA-Www`), bouton « Enregistrer ce rapport » (`save=true`), « Ce qui a changé » en tête, puis les sections dans
  l'ordre de l'API, inchworm (3 pires / 3 meilleures), questions pour un humain, texte brut (copier / télécharger),
  journal (formulaire, liste avec suppression, fil du thème courant avec compteurs, étapes manquantes et transfert),
  export d'un pack de mains (famille ou identifiants, nombre, anonymisation → texte, copier, `.txt`).
- **Vu par les regs** (`/regs?days=&stake=`) : deux boîtes façon HUD (fond sombre, nom, valeur avec `<Pct>` et
  badge de fiabilité), définitions au survol (`Hint` avec le texte de l'API) et en liste, commentaires « ce qu'un reg
  en déduit », source et fenêtre.
- Tableau de bord : raccourcis sans « prochain jalon », tuiles « Dernière séance : note A/B/C » (`/api/coach/sessions`)
  et « Entraînement aujourd'hui » (`/api/trainer/stats`). Nav : plus de point « à venir ». `AVenir.tsx` ne garde que
  la page introuvable.
- Vérifié avec Chromium/Playwright contre l'API réelle (868 parties) et `npm run dev` : 70 contrôles passés, console
  et réseau propres sur les 5 écrans et le tableau de bord ; parcours : séance normale de 3 questions au clavier
  (`A`, clic, `Entrée`, `Échap`) jusqu'au résumé ; mode pression (4 spots = 1 lot, un spot répondu, les autres expirés
  → « pas de réponse à temps », correction groupée, fin) ; item RNG réel (n° 5289, tirage 58, seuil 50 → `F` correct,
  `rng_draw: 58` bien envoyé) et question d'après-drill ; cursus et transfert ; bankroll, simulation CEV +81 (99 %,
  médiane ≈ 1 800, conforme à V10), Overdrive 40 parties/jour ; échauffement coché, carte en grand, chrono (bloc →
  Tilt → pause 10 min conservée après rechargement) ; cool-down enregistré ; semaine courante, journal ajouté puis
  supprimé, pack exporté ; survol HUD ; largeur 390 px sans débordement. `npm run build` sans erreur TypeScript.

**Décisions**
- **Montants des items d'entraînement en BB seuls** : les items ne portent pas la taille de la grosse blinde du niveau
  (drills synthétiques, erreurs réduites à `eff_stack_bb`), on ne peut donc pas écrire les jetons entre parenthèses
  sans les inventer. Partout ailleurs (pack exporté, replayer, bilan) la règle « BB (jetons) » reste.
- **Touches** : F jeter, C checker/payer/compléter, R relancer/miser/iso/3-bet/check-raise/donk, A tapis, L limper ;
  quand deux options partagent une lettre (⅓ / ⅔ / pot), la deuxième prend son chiffre ; les chiffres 1–9 désignent
  toujours la n-ième option (drills population : les pourcentages). Entrée = suivant, Échap = passer (non compté).
- **Mode pression** : lots de l'API (`batches`) ; les spots du lot sont affichés en pastilles et joués un par un avec
  8 s chacun (répondre à plusieurs spots « en même temps » au clavier n'a pas de sens) ; aucune correction avant la
  fin du lot ; un spot non répondu à temps est envoyé avec `answer: "timeout"`, que l'API note comme pire cas
  (EV perdue = meilleure − pire option) ; la série se perd à la première erreur, comme dit le `rule_fr`.
- **EV perdue d'abord** : le résumé met l'EV perdue moyenne en premier et en grand ; le taux de bonnes réponses est une
  tuile « secondaire » avec `<Pct>` (n = questions). La note A–D est une arithmétique locale aux mêmes bornes que
  l'API, et la note serveur sur les 200 dernières réponses est affichée à côté quand elle existe.
- **Question d'après-drill** (`after_question`) : deux boutons, pas d'appel serveur, pas de note ; le repère et
  l'indice de l'API s'affichent au clic. Mentionné comme « pas noté » à l'écran.
- **Pré-décision depuis l'entraîneur** : pas de troisième moteur ; le bouton active le mode du replayer
  (`savePreMode(true)`) et ouvre le premier exemple du thème de la semaine, sinon la liste des parties.
- **Items réellement servis** : `GET /api/trainer/session` sert d'abord les erreurs (`new_items` trie `mistake` avant
  `preflop`) ; avec 5 212 erreurs en stock, les 150 drills préflop et les nœuds RNG n'apparaissent pas tant que les
  erreurs ne sont pas passées. Le rendu RNG / après-drill a donc été vérifié en servant deux vrais items de la base
  à la page (réponse envoyée à la vraie route POST). Aucun item `population` n'existe encore dans la base : le chemin
  (touches chiffrées, libellés `%`, valeur mesurée avec n et IC) est écrit mais vu seulement en code.
- **Simulateur** : bouton « Simuler » plutôt qu'un recalcul à chaque mouvement du curseur (≈ 1 s par simulation à
  2 000 trajectoires) ; tant qu'on n'a pas simulé, la simulation de référence calculée à l'import est affichée, sans
  phrases (`lines` n'existe que sur `/api/simulate`). P(objectif) n'est pas une proportion d'effectif : on écrit
  « n trajectoires abouties sur N (Monte Carlo) », pas de Wilson.
- **Bankroll** : saisie à la main (les historiques ne la donnent pas), `POST /api/settings` déclenche le recalcul des
  paliers côté API, puis la page relit `/api/ladder`.
- **Chrono de bloc** : état dans `localStorage` (`spinlab.seance.chrono` : phase, début, durée, blocs, tilt) — il
  survit au rechargement et à la fermeture de l'onglet, ce qui est le but ; la transition bloc → pause est
  automatique et la pause est « forcée » au sens où le bouton de reprise anticipée est marqué « à éviter » (pas de
  verrou : l'application ne contrôle rien pendant le jeu). Cases de l'échauffement par jour de Paris
  (`spinlab.seance.warmup.AAAA-MM-JJ`).
- **Cool-down** : date par défaut = aujourd'hui (Paris) ; l'API crée une séance vide si l'import n'est pas encore
  fait, l'écran le dit. Le cool-down de test a été retiré de la base après vérification (il n'y en avait aucun avant).
- **Détecteurs de tilt** : badge rouge « réel » uniquement pour `verdict.status === 'réel'` ou `bucket.real === true`
  ; « pas de verdict » en gris, le reste en vert ; chaque proportion passe par `<Pct>` avec l'IC de l'API.
- **Hebdo** : l'ordre des sections suit l'ordre des clés de l'API ; le champ `text` (= `texts` joint) reste
  disponible en bloc préformaté repliable, copiable et téléchargeable. Le journal est rattaché par défaut au thème
  du rapport affiché ; la suppression est immédiate (pas de confirmation : une entrée de journal se ressaisit en dix
  secondes). L'export demande la famille **ou** des identifiants de mains (les identifiants l'emportent).
- **Vu par les regs** : les boîtes imitent la lecture d'un HUD (sombre, mono) mais gardent `n`, l'intervalle et le
  badge de fiabilité ; la fenêtre par défaut reste 60 jours (celle du HUD Winamax) et 30 / 90 jours sont offerts
  pour voir la dérive, avec la fenêtre dans l'URL.
- **Effets de bord des tests** : 16 réponses d'entraînement du 24/10 (dont 7 « temps écoulé » du mode pression)
  restent dans `training_attempts` et ont avancé la révision SM-2 de ces items à J+1 ; c'est visible dans « Aujourd'hui
  » et dans le cursus. Les entrées de journal de test ont été supprimées, le cool-down de test retiré, la bankroll
  réécrite à sa valeur (150 €).

**Reste**
- Aucun item `population` ni aucun item `manual` à plus de deux options n'a été vu en vrai : à revérifier au premier
  import qui en génère. Le drill « transition » (série de 3 profondeurs, même main) est entrelacé par l'API ; l'écran
  ne fait qu'afficher « transition k/3 ».
- CSS `.nav-link.soon` / `.shortcut.soon` désormais inutilisés (laissés, inoffensifs).

## Refonte visuelle (24/10/2026)

Retour du joueur : trop de texte, textes mal alignés ou qui sortent des boîtes, site blanc sans identité, pas de
graphiques, « Ce qui a changé » et « Ce qui coûte » illisibles. Refonte de toutes les pages sauf Entraîneur et
Replayer (refaits en parallèle autour du composant de table, `components/table/` + `table.css`).

**Fait**
- **Jetons de design** sur `:root` (`styles.css`) : `--bg #121417`, `--surface #1b1f24`, `--surface-2 #23282f`,
  `--border #2e343c`, `--text #e8e6e1`, `--text-2 #b9b6ae`, `--muted #8a877f`, `--accent #e6a93b` (ambre : actions,
  repère principal, palier courant), `--accent-2 #3987e5`, `--good #0ca30c` (+ `--good-text #4cc45a` pour le texte
  petit), `--warn #fab219`, `--bad #e66767`, `--felt #1d5a3c`, `--felt-edge #0f3a26`, `--chip #c9302c`, `--radius`
  12 px, `--radius-sm` 8 px, `--font` (système, Inter si dispo), `--mono`. `color-scheme: dark`, fond explicite sur
  `html` et `body` (et dans `index.html` pour éviter l'éclair blanc). Les anciens noms (`--gain`, `--loss`,
  `--accent-soft`, `--felt-dark`…) sont conservés comme alias ; **aucune classe CSS n'a été supprimée** (celles du
  replayer et de l'entraîneur sont restylées en sombre, les nouveaux écrans ont leur propre feuille).
- **Primitives** (`ui.tsx`, API des anciens composants inchangée) : `Tile size="hero"|"sm"`, `Kpi`, `StatN` (n et
  fourchette en petit gris sous le chiffre), `Delta` (▲▼ coloré), `Fold` (`<details>` « Voir le détail »), `usePaged`
  + `MoreRow` (5–8 visibles puis « Voir plus »), `Status` (statut fixe avec icône + libellé : bon / attention / grave
  / critique / neutre), `Gauge` (repères d'échantillon, échelle racine), `Compare` (réel contre attendu), `Seg`.
  `Pct` garde `61 % (n = 18, [38 ; 80])` en ligne et gagne `stack` (effectif sous le chiffre).
- **Graphiques** `components/charts/` : `LineChart`, `BarChart`, `DivergingBars`, `Sparkline`, `StackBar` +
  `chartUtils` (mesure du conteneur, graduations rondes, chemin de barre arrondie, position d'info-bulle).
  Méthode dataviz : une échelle par graphique (jamais de double axe : « résultats par semaine » = deux graphiques),
  lignes 2 px, barres ≤ 24 px arrondies 4 px côté données avec 2 px d'espace, grille et axes en filet, légende dès
  deux séries et aucune pour une seule, étiquettes directes sélectives (fin de série, extrêmes), réticule +
  info-bulle sur les lignes (← → au clavier), info-bulle par barre, texte en couleur de texte. Palette catégorielle
  `#3987e5 / #d95926 / #199e70` validée avec `validate_palette.js --mode dark --surface #1b1f24` (toutes les
  vérifications passent : bande de luminosité, chroma, séparation CVD ΔE 9,4, vision normale ΔE 26,5, contraste
  ≥ 3:1). Polarité vert `#0ca30c` / rouge `#e66767`, gris neutre `#383835` au centre ; statuts `#0ca30c / #fab219 /
  #ec835a / #d03b3b` toujours avec icône + libellé.
- **Bilan** : en-tête = CEV corrigé en héros avec sa fourchette dessous, CEV brut / point mort / P(> +38) / P(> +55)
  à côté, jauge d'échantillon (300 / 500 / 1 000 / 2 000 / 3 000 / 7 000) avec le rappel σ en une ligne ; courbe du
  CEV cumulé moyen (`cev_cum_mean`) avec bande ±1,96 σ/√n (σ = `cev_sd`), CEV glissant (`window` = 100) en seconde
  série, repères point mort et +55 ; euros cumulés en aire ; décomposition du résultat en barres divergentes (somme
  = réel affichée) ; victoires et tapis réels contre attendus en jauges comparatives ; zones et positions triées ;
  multiplicateurs tirés en colonnes ; euros et CEV par semaine (par jour si moins de deux semaines) ; fuites top 5,
  erreurs classées et audit en sections compactes repliées. Filtres en une rangée (période avec préréglages, cave,
  méthode, mode euros). Les anciens blocs « réservés » (règles, tilt, ce qui a changé) sont remplacés par des liens
  « Voir aussi » vers les pages qui les servent.
- **Tableau de bord** : 4 tuiles héros (CEV corrigé de la cave du palier courant avec fourchette, parties sur 7 jours,
  thème, dernière séance), sparkline du CEV cumulé moyen de la cave principale (recalculé côté web sur la cave seule
  car la série de l'API cumule toutes les caves), import en carte repliée, bandeau fin « jamais pendant une séance »,
  raccourcis en grille avec glyphes.
- **Fuites** : thème en carte héros ; « ce qui coûte » = top 5 (`limit=5`), ligne « et N autres familles, −X
  jetons/100 » depuis `others`, « Voir plus » charge `limit=50` une fois puis révèle par paquets de 10 ; forces et
  manques en 5 lignes ; audit en tableau compact à statuts, détail par classe en accordéon.
- **Hebdo** : « Ce qui a changé » en tableau structuré depuis `changes` (bougé / nouvelle / disparue, avant, après,
  écart ▲▼, n avant → après ; trié par |écart| ; 8 lignes puis « Voir plus »), CEV cumul / 60 j et parts de récréatifs
  des deux caves les plus jouées en chiffres clés ; le champ `text` n'est plus affiché en bloc : accordéon « Texte
  complet du rapport » (copier / télécharger). Puis cartes compactes : bilan (3 chiffres + sparkline des euros de la
  semaine via `/api/bilan/series` sur les dates de la semaine), thème et transfert, fuites (5), audit, dérives,
  palier en jauges (`CritBars`), tilt en badges (lignes du `summary`, étiquette raccourcie, σ-note exclue), séances
  R8, inchworm, questions, journal (formulaire replié), export (replié).
- **Progression** : tuiles héros, échelle des paliers en frise verticale avec les critères en jauges sur le palier
  courant, simulateur (4 tuiles + barre d'issues empilée + colonnes P(objectif) par nombre de parties), Overdrive
  compact (table des statuts repliée), repères de variance en petite table avec les tables par cave / tables.
- **Séance** : trois colonnes Avant / Pendant / Après (empilées sous 980 px), bouton Tilt rouge bien visible, séances
  passées en tableau compact avec infractions en badges (`after_midnight` → « après minuit », etc.), détecteurs en
  cartes à un chiffre avec « écart réel » seulement quand l'API le dit ; les buckets (minute / tables / heure) et
  les sources sont repliés.
- **Parties / Partie / Regs / À propos** : même langage ; Regs en deux cartes HUD avec gros chiffres, n et intervalle
  en petit, définitions repliées. `DecisionPanel` restylé (verdict en badge, 3 chiffres clés, table d'EV compacte,
  explication et preuves en accordéon), API du composant inchangée.
- **Vérifié** (Chromium/Playwright 1.63 contre l'API réelle, 866 parties) : 12 routes × 2 largeurs (1 280 et
  390 px), captures `design-*.png` dans le scratchpad, aucune erreur ni avertissement console, aucune requête en
  échec, `document.documentElement.scrollWidth <= innerWidth` partout (la barre de navigation défile
  horizontalement à l'intérieur de son conteneur) ; info-bulle + réticule au survol et au clavier, info-bulle par
  barre, préréglage de période → URL, « Voir plus » des fuites (5 → 15 → 25 avec `limit=50`), « Voir plus » de
  l'hebdo (8 → 16), accordéons. `npm run build` passe.

**Décisions**
- La courbe du CEV commence à la 10e partie et la bande à la 30e : avant, ±1,96 σ/√n (±255 à n = 10) écrase l'échelle.
  Dit dans le sous-titre du graphique.
- Les statuts d'audit sont traduits en trois états fixes : dans la cible (bon), trop rare (attention), trop fréquent
  (grave) ; le drapeau complet et la source restent en info-bulle.
- « Ce qui a changé » : une famille apparue compte comme un écart négatif (nouveau coût), une famille disparue comme
  un écart positif ; ▲ = la fuite coûte moins qu'avant. L'API ne donne pas de n pour les familles apparues /
  disparues au-delà de `n` : affiché tel quel.
- Les tuiles « parties sur 7 jours » et la sparkline lisent la série toutes caves une seule fois ; le CEV héros
  vient de `/api/bilan?stake=` (fourchette bootstrap exacte) sur la cave du palier courant (`/api/ladder`, 8 ms).
- Pas de graphique en camembert pour les multiplicateurs (comparaison de valeurs proches) : colonnes avec la part en
  info-bulle.
- Le CEV d'une séance n'est plus affiché dans le tableau des séances (il « ne prouve rien », la note juge le
  processus) ; il reste dans l'inchworm de l'hebdo où il sert à classer.

**Reste**
- Les pages Entraîneur et Replayer sont de l'autre agent : si leur build échoue, ce n'est pas corrigé ici.
- Les étapes d'échauffement dont le texte dépasse 110 caractères sont coupées à la première « : » avec le texte
  complet derrière « détail » (le gabarit `recall` liste les nœuds) ; un gabarit plus court côté API serait mieux.

## Table / entraîneur (24/10/2026)

**Fait**
- Nouveau dossier `src/components/table/` : `PokerTable` (table ovale CSS vue de dessus : héros en bas au centre, à 3 les
  adversaires en haut à gauche / à droite, en tête-à-tête en haut au centre ; jeton « D », mises devant les sièges avec
  jeton et montant, pot qui monte en douceur, tableau avec emplacements vides, rue et niveau de blindes, chrono circulaire
  du mode pression, bandeau « passer l'animation / vitesse »), `Seat` (cartes du héros en 4 couleurs, dos pour les
  adversaires, cartes retournées à l'abattage, plaque nom + tapis en BB (jetons), position, badges TAPIS / COUCHÉ /
  GAGNE / PERD, halo sur le siège qui doit agir), `ActionBar` (trois gros boutons façon Winamax [Se coucher]
  [Parole / Suivre X] [Miser / Relancer / Tapis], rangée de tailles, touches F / C / R / A, 1…9, flèches, Entrée, Échap,
  tirage RNG, options absentes grisées ; drills population en trois gros boutons 1/2/3), `HandHistory` (par rue,
  héros surligné, rue courante ouverte, pot après chaque action, badges de verdict cliquables, abattage), `RevealPanel`
  (verdict en grand, EV perdue, meilleure option, table d'EV compacte, source, hypothèse, révision, explication
  **repliée**, question d'après-drill, bouton Suivant), `DecisionCard` (replayer : verdict, joué vs meilleure, garde-fou,
  table d'EV population / équilibre, explication repliée, adversaire avec 2–3 preuves, boutons entraînement),
  `EvRows`, `useTimeline` (lecture image par image, vitesse mémorisée), `replay.ts` (logique pure : images de la main,
  textes français des actions, regroupement des options).
- `src/tableTypes.ts` (types de l'état de table), `src/apiTable.ts` (`handState`, `trainerItem`, `trainerSession` typée
  avec `table`), `src/table.css` (jetons partagés `--felt`, `--accent`… avec repli), `trainerText.ts` remanié
  (`optionsOf`, `labelOf`, `rngView` ; `optionViews` supprimé).
- **Entraîneur** refait autour de la table : en-tête compact (mode, thème en badge, compteur k / n, EV perdue cumulée,
  série), la main se **rejoue** action par action jusqu'au moment de la décision, barre d'action, révélation à droite
  (historique dessous, toutes rues ouvertes) ; pression : relecture éclair (×2,5) puis chrono 8 s sur la table,
  correction du lot en cartes compactes ; population : carte question centrée ; synthèse en tuiles (EV perdue moyenne en
  grand, note, bonnes réponses avec n, série, temps) ; cursus et transfert en cartes à barres.
- **Replayer** refait : images calculées localement depuis `/api/hands/{id}` (`framesFromHand`), options des décisions
  via `/api/hands/{id}/state?ord=` (préchargées par spot) ; ← → images, Espace lecture auto, N décision suivante,
  Home / End, boutons de rue + Abattage / Fin ; à l'abattage les cartes adverses se retournent, résultats sur les
  sièges ; pré-décision : la lecture s'arrête avant chaque décision, barre d'action active, EV perdue locale (table EV
  population), compteur `sessionStorage` inchangé ; chance des tapis en encart compact.
- **Vérifié** : la logique locale des images (`buildFrames`) comparée à `/api/hands/{id}/state?ord=k` sur 120 vraies
  mains : 847 images, 0 écart (rue, tableau, pot, à payer, qui parle, tapis, mises, couché, tapis, bouton).
  Chromium/Playwright contre l'API réelle à 1 280 et 390 px : entraîneur avec 6 items réels (main ajoutée KK face à
  un limp avec 2 tailles iso / tapis, nœud RNG n° 5289 avec tirage 58, erreur flop face à une mise, tête-à-tête flop
  ⅓ pot, drill population 40/55/70 %, tapis ou jeter en SB), réponses au clavier (R puis 1, C, F, A, 2), révélation,
  Entrée → suivant, synthèse, cursus, transfert ; pression (lot de 3, chrono visible, correction du lot) ; replayer
  (tête-à-tête 4 décisions avec tailles ⅓ / ⅔ / pot, tapis + abattage à 3, tapis préflop tête-à-tête), pré-décision
  (réponse, EV perdue 0,77 BB puis 0,25 BB, Échap dans la rangée des tailles ne passe plus la décision) ; aucune erreur
  console, aucun débordement horizontal aux deux largeurs. Captures `scratchpad/table-*.png`. `npm run build` passe.

**Décisions**
- Image k d'une main = état **avant** l'action k (même convention que `/state?ord=k`) ; pour un item d'entraînement la
  dernière image est l'état de l'API lui-même ; au replayer une image de fin est ajoutée (tableau complet quand les
  tapis font tomber les cartes, cartes montrées, résultats, mises ramassées). Conséquence assumée : après l'action qui
  clôt une rue, l'image montre déjà la carte suivante, comme en partie.
- Pot affiché = pot total, mises de la rue comprises (c'est `pot_bb` de l'API et le chiffre des explications) ; les
  mises restent devant les sièges jusqu'au changement de rue.
- Animation : démarre blindes posées, 350 ms par action, 800 ms quand une rue tombe, vitesses lent / normal / rapide
  (`localStorage` `spinlab.table.speed`) ; Espace / Entrée / Échap la passent ; en pression ×2,5 et le chrono ne
  démarre qu'à la fin ; le temps de réponse est compté depuis la fin de l'animation. Purement visuelle : construite
  depuis `history`, rien n'est révélé.
- Barre d'action : R choisit directement s'il n'y a qu'une taille, sinon ouvre la rangée (1…n, flèches, Entrée,
  Échap) ; A = tapis direct ; la barre écoute le clavier en phase de capture et marque les touches traitées
  (`defaultPrevented`) pour que Échap dans la rangée ne « passe » pas la décision. Libellés refaits en français avec
  virgule (« Suivre 5,2 BB », « Miser 1,3 BB (⅓ pot) », « Tapis 18 BB »).
- Mot d'action affiché 1,5 s **sur la plaque** du joueur (comme Winamax), couleur par type (gris blindes / couché, bleu
  parole / suit, or mise / relance, rouge tapis) ; absent sur l'image de fin pour ne pas cacher les résultats.
- Pré-décision : pas de lecture anticipée — une décision dépassée par un saut de rue n'est pas révélée tant qu'elle n'est
  pas jouée ou passée (encart « Décision non jouée » avec retour). N depuis l'image courante joue la décision à cet
  indice (bug de la première version : elle était sautée).
- « Cas limite » à la révélation = réponse jugée incorrecte par l'API avec EV perdue < 0,10 BB.
- Mise en page : grille table + colonne de 360 px au-delà de 1 000 px, empilée en dessous ; coordonnées de sièges
  distinctes écran large / ≤ 720 px (cartes du héros réduites, centre plus bas) ; hauteur de table fixe (430 / 400 /
  380 px) pour que rien ne saute d'un item à l'autre.
- Items d'entraînement : adversaires « Joueur n » de l'API ; replayer : noms réels (comme avant).
- `DecisionPanel.tsx` n'est plus utilisé par le replayer (laissé en place, hors de mon périmètre) ; de `preDecision.ts`
  seules les fonctions de stockage servent encore (l'évaluation se fait par identifiant d'option).
- Effets de bord des tests : **6 réponses** envoyées à la vraie route POST le 24/10 à 15h11 (items 1, 5289, 10, 53,
  5378, 5262, mode normal) ; toutes les captures suivantes ont simulé la route POST côté navigateur pour ne pas
  avancer davantage la révision espacée.

**Reste**
- Non vus en vrai avec la table : drill « transition » (série de 3 profondeurs), item à plus de 3 tailles, « temps
  écoulé » du mode pression (vérifié en code seulement : les captures répondent avant 8 s).
- Les items d'entraînement sans `table` (anciens items, population) tombent sur la carte question ; un import régénère
  la table des autres.


## Entraîneur v2 (24/10/2026, soir)

Retour du joueur : quiz population incompréhensibles, pas toutes les actions ni les bonnes tailles, écran trop serré.

**Fait**
- `components/table/ActionBar.tsx` réécrit façon Winamax : toutes les actions légales toujours proposées
  ([Se coucher] [Parole / Suivre X] [Miser X / Relancer à X / Tapis]), rangée de crans (préflop 2 / 2,5 / 3 BB / pot /
  tapis ; postflop ⅓ ½ ⅔ pot / pot / tapis ; face à une mise min / 2,5× / 3× / pot / tapis), curseur, champ en BB avec les
  jetons, touches F C R A, 1–5, ← →, Entrée. Quand il ne reste que le tapis, pas de curseur. L'action émise est libre
  (`FreeAction` : kind + montant) ; la correspondance avec le menu évalué est faite par le serveur (`core/trainer/menu.py`)
  et, pour le replayer qui note localement, par `components/table/actions.ts` (`matchAction`, même règle).
- `legalActions()` : relance minimale = plus grosse mise de la rue + dernier incrément (1 BB par défaut), relance pot =
  engagé + à payer + (pot + à payer), bornes au tapis ; pas 0,25 BB sous 12 BB de tapis, 0,5 sinon.
- `components/table/Reveal.tsx` (remplace RevealPanel) : large, sous la table : verdict, EV perdue, « Toi / Meilleure »,
  note de correspondance, `EvBars` (EV de chaque option en barres, zéro = jeter, meilleure en vert, « toi » marqué),
  faits clés extraits de l'explication (lignes avec % et n, « sous l'équilibre », garde-fou), détail replié, Suivant.
- `components/table/PopulationQuiz.tsx` : phrase construite depuis `metric / position / players / street / taille`
  (« Un adversaire limpe, tu iso-relances. Sur 100 fois, combien de fois le limpeur se couche ? »), trois gros boutons,
  jauge 0–100 avec intervalle à 95 % et effectif. Au plus deux quiz par séance (serveur).
- `pages/Entraineur.tsx` : mode « focus » (titre et onglets masqués pendant la séance), en-tête fin, ligne de contexte
  (source, tapis effectif, garde-fou, transition, révision), table, barre ou correction, historique aéré à droite
  (collant), Espace ne fait plus défiler la page, retour en haut à chaque question.
- `Seat.tsx` : étiquette d'adversaire (`seat.tag`) sous le tapis ; replayer : étiquettes depuis `/decisions`
  (`withTags`). Plus de bulle d'action pour les blindes.
- Item : `table.options` = menu complet (toutes les options évaluées, taille en BB) et `table.menu` (`raw` / `zone`),
  `ev_table` = le menu avec équité, folds observés, n.

**Décisions**
- Jamais d'option grisée : la barre est celle de Winamax ; c'est la correction qui dit si la taille jouée est dans le
  menu (« classée comme ⅔ pot ») ou hors menu (comptée comme la pire option).
- Préflop en mode `zone` : seules la bonne option et l'action jouée portent une EV ; les autres affichent « — » avec la
  note ; drills de grille : EV approchée affichée telle quelle.
- Quiz population hors table, volontairement court et visuel ; ils ne portent pas d'EV.

**Vérifié** : build strict, séance réelle en Chromium (1 280 et 390 px, POST de réponse simulé), replayer en pré-décision
avec taille libre, zéro erreur console. Captures : scratchpad `final/tr-*.png`, `final/rp-*.png`.
