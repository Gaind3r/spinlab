# SpinLab — mode d'emploi

SpinLab analyse tes parties d'Expresso Winamax et t'entraîne dessus. Tout tourne sur ton Mac, sans compte, sans
internet, sans intelligence artificielle à l'exécution : chaque chiffre est calculé à partir de tes mains et accompagné
de son effectif (« n = … ») et de sa source.

**Règle d'or : jamais pendant une séance.** Winamax interdit toute aide en temps réel. SpinLab sert **avant** (échauffement,
entraînement) et **après** (import, bilan, revue). L'import refuse d'ailleurs de tourner si une main a moins de 10 minutes.

## 1. Lancer l'application

1. Double-clique sur `lancer.command` (dans le dossier SpinLab).
   - La première fois, il installe ce qui manque (Homebrew, Python 3.12, Node 22, puis les dépendances) : compte 5 à
     10 minutes et laisse la fenêtre ouverte. Si macOS bloque le fichier : clic droit → Ouvrir, ou dans Réglages →
     Confidentialité et sécurité → « Ouvrir quand même ».
   - Il te demande une fois où sont tes historiques Winamax (voir ci-dessous) ; tu peux laisser vide et importer plus
     tard depuis l'écran d'accueil.
2. Le navigateur s'ouvre sur `http://127.0.0.1:8765/`. Laisse la fenêtre du Terminal ouverte pendant que tu utilises
   SpinLab ; ferme-la pour arrêter.

Sans double-clic (Terminal) : `make install && make install-web && make dev`, puis `http://127.0.0.1:5173/`.

## 2. Importer tes parties

Les historiques Winamax sont des fichiers texte, un par partie (`20261021_Expresso(1206610705)_real_holdem_no-limit.txt`)
plus un fichier de résumé (`…_summary.txt`). Le dossier d'export se règle dans le client Winamax (Options → historique
des mains). Tu peux aussi importer un zip.

- **Depuis l'écran d'accueil** : colle le chemin du dossier ou du zip dans « Importer », clique. L'import ajoute les
  nouvelles mains, ignore les doublons, puis relance toute la chaîne d'analyse (typage des adversaires, statistiques de
  population, verdict de chaque décision, fuites, thème de la semaine, entraînement, paliers, tilt, rapport). Compte
  1 à 2 minutes pour 1 000 parties nouvelles ; la toute première analyse de 800 parties prend 5 à 10 minutes.
- **Depuis le Terminal** : `.venv/bin/python -m cli.main import ~/Documents/Winamax/history` (ou un zip).
- **Surveillance** : `.venv/bin/python -m cli.main watch ~/Documents/Winamax/history --loop` importe les nouveautés
  toutes les 5 minutes, **sauf** si une main de moins de 10 minutes est détectée (séance en cours : il le dit et attend).
- `lancer.command` relance l'import du dossier mémorisé à chaque démarrage (`data/export_dir.txt` pour le changer).

Conventions d'import (modifiables dans `config/exclusions.yaml`) : freerolls ignorés ; partie sans résumé où tu es
éliminé à la dernière main = défaite ; fichier coupé (partie non terminée) = hors totaux mais mains analysées.

## 3. Les écrans

- **Tableau de bord** : état de la base (parties, mains, dernier import), import, thème de la semaine, dernière dérive
  de population, dernière note de séance, raccourcis.
- **Bilan** : d'abord ton **niveau de jeu, chance retirée** (CEV en jetons par partie, fourchette à 95 %, version
  corrigée des cartes reçues, point mort ≈ +38, probabilité d'être au-dessus de +38 et de +55), puis le **résultat** en
  euros décomposé (mérité + chance des tapis + multiplicateurs x2 / x4+ + cartes), victoires réelles et attendues, tapis
  gagnés et attendus, zones (préflop / postflop, tête-à-tête / à 3, pots limpés) et positions, fuites, erreurs
  classées, audit de range. Filtres : période, cave, méthode de CEV (`hero_called` par défaut, `last_action` comme les
  anciens bilans), mode euros. Repères : 300 parties = rien, 1 000 = tendance (±27), 2 000 = palier (±19), 3 000 =
  verdict provisoire (±15), 7 000 pour distinguer +40 de +50.
- **Parties** : liste des parties (date, cave, place, multiplicateur, résultat, CEV, mains, drapeaux), puis les mains
  d'une partie, puis le **Replayer**.
- **Replayer** : la main rue par rue, cartes en 4 couleurs, montants en BB (jetons entre parenthèses). À chaque décision :
  verdict (erreur / manque à gagner / bonne / très bonne / neutre / cas limite), EV de chaque option contre l'adversaire
  **tel qu'il a été typé** et, à côté, « sous l'équilibre », l'explication chiffrée, le garde-fou éventuel (R1…R9),
  l'étiquette de l'adversaire avec ses preuves. **Mode pré-décision** : la main s'arrête avant chacune de tes décisions,
  tu réponds (F jeter, C checker/payer, R relancer, A tapis), puis tu vois. Boutons « Ajouter à l'entraînement » et
  « Cas limite ».
- **Mes fuites, mes forces** : familles d'erreurs classées par jetons perdus pour 100 parties (avec effectif et tendance
  sur 4 semaines), ce qui rapporte, les manques (options gagnantes jamais prises), le **thème de la semaine** et l'audit
  de range (ex. « river, rien en main : bluff pris 20 % (n = 341), cible ≈ 25 % »).
- **Entraîneur** : séances de 30 décisions (≈ 15 min) qui se jouent **à la table, comme sur Winamax** : la main se
  rejoue action par action jusqu'à ton tour, puis la barre d'action s'active avec les mêmes boutons qu'en partie
  ([Se coucher] [Parole / Suivre] [Miser / Relancer / Tapis]), les crans de taille (2 BB, 2,5 BB, 3 BB, pot, tapis
  préflop ; ⅓, ½, ⅔ pot, pot, tapis après le flop), un curseur et un champ de montant. Touches : F, C, R, A, 1 à 5 pour
  les crans, ← → pour ajuster, Entrée pour valider. Tu joues n'importe quelle taille ; SpinLab la rapproche de la taille
  évaluée la plus proche et te le dit. Après ta décision : verdict, EV perdue, **EV de chaque option en barres** (toutes
  les actions que le moteur a évaluées sur ce spot, pas seulement deux), les deux ou trois chiffres qui expliquent, le
  détail replié. L'étiquette de l'adversaire (récréatif · limpeur, reg, inconnu) est affichée sur sa plaque, comme une
  note Winamax. Les séances mélangent tes erreurs réelles, les grilles préflop (tapis/jeter, bouton à 3, calls face à
  tapis, iso, transitions, tapis inégaux) et au plus deux **quiz population** (« sur 100 fois, combien de fois le limpeur
  se couche ? », réponse mesurée avec son effectif). Répétition espacée (1, 3, 7, 14, 30 jours), mode pression (8 s),
  mode RNG pour les nœuds mixtes. Le score est l'**EV perdue moyenne**, jamais le seul taux de bonnes réponses. Onglets
  Cursus et Transfert (drill contre vraies mains). Chaque décision porte son **niveau de preuve** : *calculé* (Nash,
  grilles, équités : à apprendre par cœur), *mesuré* (population, n ≥ 100), *tendance* (30 ≤ n < 100), *règle* (table de
  la spec faute d'effectif) ou *modélisé* (EV approchée sans effectif). Par défaut, les séances ne servent que les quatre
  premiers ; une case permet d'inclure les décisions modélisées. Une option affichée « non retenue » est évaluée mais
  écartée de la recommandation (ex. tapis d'ouverture à 25 BB), avec la raison.
- **Progression** : paliers de montée (1 000 parties à CEV corrigé ≥ +55 et 0 infraction R1 pour passer à 3 tables,
  5 € à 375 €, etc.), bankroll modifiable, simulateur (probabilité d'atteindre 375 €, nombre de parties médian, risque
  de redescente et de faillite), planificateur Overdrive, repères de variance.
- **Séance** : échauffement de 2–3 minutes, carte « injection de logique » (ton texte), chrono de bloc 75 min avec pause
  forcée, bouton **Tilt** (arrêt, pause 10 min), cool-down (mental hand history + note A/B/C), respect de tes règles de
  séance (2 tables, 2 h, pas après minuit, −20 €/jour, pause après deux coolers) et, à part, les détecteurs de tilt
  fondés sur la littérature (fenêtre de 12 mains après une grosse perte, etc.), chacun avec son effectif.
- **Hebdo** : rapport automatique de la semaine (ce qui a changé, fuites, transfert du thème précédent, audit, dérives
  de population, palier, tilt, règles), vue « inchworm » (pires et meilleures séances), questions à poser à un humain,
  journal « hypothèse → drill → relance du filtre », export d'un pack de mains pour un Discord ou un coach.
- **Vu par les regs** : exactement les stats du HUD Winamax calculées sur toi (BVTP, PFR, LSB, BTPR, C-BET, BBFR, mains)
  sur 60 jours, avec ce qu'un reg en déduit.
- **À propos** : ce que le logiciel ne peut pas faire (variance, cause du tilt…) et les sources.

## 4. Vérifier que tout est juste

`make validate` (ou `.venv/bin/python -m cli.main validate`) recalcule les chiffres des anciens bilans (parties, euros,
CEV, tapis, population, verdicts de mains de référence, simulateur) et dit ce qui est dans la tolérance. Les écarts
connus sont expliqués dans `NOTES.md`.

## 5. Où sont mes données

Tout est dans le dossier `data/` : `spinlab.db` (la base), `raw/` (tes historiques si tu les y copies), `cache/`
(équités calculées), `lancer.log` / `api.log`. Rien ne sort de ton Mac. Pour repartir de zéro : supprime `data/spinlab.db`
et relance un import.

## 6. En cas de problème

- « Séance en cours ? Import refusé » : une main de moins de 10 minutes a été vue ; réessaie plus tard.
- Le navigateur affiche une page vide : attends la fin de la construction de l'interface dans le Terminal, puis
  recharge ; ou lance `make dev` et ouvre `http://127.0.0.1:5173/`.
- Un chiffre te paraît faux : ouvre la main dans le replayer, l'explication donne la source, l'effectif et l'hypothèse
  d'adversaire ; `NOTES.md` liste les conventions.
