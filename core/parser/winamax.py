"""Parser des historiques et résumés Winamax (Expresso 3-max), tolérant aux variantes de format.

Faits de format vérifiés sur les fichiers réels (section 5.1) :
- un fichier d'historique par tournoi + un fichier de résumé `..._summary.txt` ;
- en-tête `Winamax Poker - Tournament "Expresso" buyIn: 0.93€ + 0.07€ level: 1 - HandId: #a-b-c - Holdem no limit (10/20) - YYYY/MM/DD HH:MM:SS UTC` ;
- blindes à deux `(sb/bb)` ou trois `(ante/sb/bb)` nombres ;
- un seul horodatage par main (UTC) ;
- `*** TURN *** [a b c][d]`, `*** RIVER *** [a b c d][e]` (tableau cumulé) ;
- pas de ligne « Uncalled bet » : la mise non payée reste dans `Total pot` et revient via `collected` ;
- `raises N to M` : M = total engagé sur la rue ; `calls N` / `bets N` : N = jetons ajoutés.
"""
from __future__ import annotations

import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

import yaml

from core import CONFIG_DIR
from core.models import Action, Hand, HandPlayer, Tournament, TournamentSummary

HERO_DEFAULT = "Hero"      # nom du héros des fixtures anonymisées ; à l'import réel, le héros est détecté (« Dealt to »)


class ParseError(ValueError):
    pass


# ----------------------------------------------------------------------------------------------------------------
# utilitaires
# ----------------------------------------------------------------------------------------------------------------
_HEADER_RE = re.compile(
    r'^Winamax Poker - Tournament "(?P<name>[^"]+)" buyIn: (?P<buy>.+?) level: (?P<level>\d+) - '
    r"HandId: #(?P<hid>[\d-]+) - (?P<game>.+?) \((?P<blinds>[\d.,kKmM/]+)\) - "
    r"(?P<ts>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) UTC\s*$"
)
_TABLE_RE = re.compile(r"^Table: '(?P<table>.+?)' (?P<max>\d+)-max .*Seat #(?P<btn>\d+) is the button")
_SEAT_RE = re.compile(r"^Seat (?P<seat>\d+): (?P<name>.+?) \((?P<stack>[\d.,kKmM]+)\)\s*$")
_DEALT_RE = re.compile(r"^Dealt to (?P<name>.+?) \[(?P<cards>[^\]]+)\]")


def detect_hero(text: str) -> Optional[str]:
    """Pseudo du héros d'un historique Winamax : le seul joueur dont les cartes sont distribuées (« Dealt to <pseudo> »)."""
    for line in text.splitlines():
        m = _DEALT_RE.match(line.strip())
        if m:
            return m.group("name")
    return None
_STREET_RE = re.compile(r"^\*\*\* (?P<street>ANTE/BLINDS|PRE-FLOP|FLOP|TURN|RIVER|SHOW DOWN|SUMMARY) \*\*\*(?P<rest>.*)$")
_COLLECTED_RE = re.compile(r"^(?P<name>.+?) collected (?P<amt>[\d.,kKmM]+) from (?P<pot>pot|main pot|side pot \d+)")
_SHOWS_RE = re.compile(r"^(?P<name>.+?) shows \[(?P<cards>[^\]]+)\]")
_TOTAL_RE = re.compile(r"^Total pot (?P<amt>[\d.,kKmM]+)")
_BOARD_RE = re.compile(r"^Board: \[(?P<cards>[^\]]+)\]")
_SUMMARY_SEAT_RE = re.compile(r"^Seat (?P<seat>\d+): (?P<name>.+?) (?:\([^)]*\) )*(?:showed|mucked) \[(?P<cards>[^\]]+)\]")
_ACTION_RE = re.compile(
    r"^(?P<name>.+?) (?P<verb>posts small blind|posts big blind|posts ante|posts dead blind|folds|checks|calls|bets|raises)"
    r"(?: (?P<a>[\d.,kKmM]+))?(?: to (?P<b>[\d.,kKmM]+))?(?P<allin> and is all-in)?\s*$"
)
_MONEY_RE = re.compile(r"([\d.,]+)\s*€")


def parse_amount(text: str) -> int:
    """`1 234`, `1,5k`, `2.5M`, `560` → entier de jetons."""
    t = text.strip().replace(" ", "").replace(" ", "")
    mult = 1
    if t and t[-1] in "kK":
        mult, t = 1000, t[:-1]
    elif t and t[-1] in "mM":
        mult, t = 1_000_000, t[:-1]
    t = t.replace(",", ".")
    return int(round(float(t) * mult))


def parse_money(text: str) -> float:
    t = text.strip().lower()
    if t in ("free", "ticket", "gratuit") or t.startswith("ticket"):
        return 0.0
    m = _MONEY_RE.search(text)
    if m:
        return float(m.group(1).replace(",", "."))
    try:
        return float(t.replace("€", "").replace(",", "."))
    except ValueError:
        return 0.0


def parse_buyin(text: str) -> tuple[float, float]:
    """`0.93€ + 0.07€` → (0.93, 0.07) ; `Free` → (0, 0) ; `Ticket` → (0, 0)."""
    parts = [p.strip() for p in text.split("+")]
    if len(parts) >= 2:
        return parse_money(parts[0]), parse_money(parts[1])
    return parse_money(parts[0]), 0.0


def parse_ts(text: str) -> datetime:
    return datetime.strptime(text, "%Y/%m/%d %H:%M:%S").replace(tzinfo=timezone.utc)


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def tournament_id_from_name(table_or_name: str) -> Optional[int]:
    m = re.search(r"\((\d+)\)", table_or_name)
    return int(m.group(1)) if m else None


# ----------------------------------------------------------------------------------------------------------------
# historique
# ----------------------------------------------------------------------------------------------------------------
def _split_hands(text: str) -> list[list[str]]:
    blocks: list[list[str]] = []
    cur: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if line.startswith("Winamax Poker - "):
            if cur:
                blocks.append(cur)
            cur = [line]
        elif cur:
            cur.append(line)
    if cur:
        blocks.append(cur)
    return blocks


def _parse_hand(lines: list[str], hero: str, idx_fallback: int) -> Hand:
    m = _HEADER_RE.match(lines[0])
    if not m:
        raise ParseError(f"en-tête non reconnu : {lines[0][:120]}")
    buyin, fee = parse_buyin(m.group("buy"))
    blinds = [parse_amount(x) for x in m.group("blinds").split("/")]
    if len(blinds) == 3:
        ante, sb, bb = blinds
    elif len(blinds) == 2:
        ante, (sb, bb) = 0, blinds
    else:
        raise ParseError(f"blindes non reconnues : {m.group('blinds')}")
    hid = m.group("hid")
    parts = hid.split("-")
    idx = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else idx_fallback
    name = m.group("name")
    hand = Hand(
        id=hid, tournament_id=0, tournament_name=name, idx=idx, played_at=parse_ts(m.group("ts")),
        level=int(m.group("level")), sb=sb, bb=bb, ante=ante, button_seat=0, hero=hero, buyin=buyin, fee=fee,
    )

    street = "setup"
    order = 0
    committed_street: dict[str, int] = {}
    names: list[str] = []
    action_re: Optional[re.Pattern] = None
    in_summary = False
    sb_poster = bb_poster = None

    def new_street(s: str) -> None:
        nonlocal street
        street = s
        for n in names:
            committed_street[n] = 0

    for line in lines[1:]:
        if not line.strip():
            continue
        tm = _TABLE_RE.match(line)
        if tm:
            hand.button_seat = int(tm.group("btn"))
            tid = tournament_id_from_name(tm.group("table"))
            if tid:
                hand.tournament_id = tid
            continue
        if street == "setup":
            sm = _SEAT_RE.match(line)
            if sm:
                p = HandPlayer(name=sm.group("name"), seat=int(sm.group("seat")), stack_start=parse_amount(sm.group("stack")),
                               position="", is_hero=(sm.group("name") == hero))
                hand.players.append(p)
                names.append(p.name)
                committed_street[p.name] = 0
                continue
        stm = _STREET_RE.match(line)
        if stm:
            s = stm.group("street")
            rest = stm.group("rest")
            if s == "ANTE/BLINDS":
                new_street("preflop")
                if action_re is None:
                    action_re = _build_action_re(names)
            elif s == "PRE-FLOP":
                # les blindes restent engagées sur la rue préflop
                street = "preflop"
            elif s in ("FLOP", "TURN", "RIVER"):
                cards = re.findall(r"\[([^\]]*)\]", rest)
                board = " ".join(cards).split()
                if len(board) >= {"FLOP": 3, "TURN": 4, "RIVER": 5}[s]:
                    hand.board = board
                else:  # tableau non cumulé : on complète
                    hand.board = (hand.board + board)[: {"FLOP": 3, "TURN": 4, "RIVER": 5}[s]]
                new_street(s.lower())
            elif s == "SHOW DOWN":
                hand.went_to_showdown = True
                street = "showdown"
            elif s == "SUMMARY":
                in_summary = True
                street = "summary"
            continue
        if in_summary:
            tm2 = _TOTAL_RE.match(line)
            if tm2:
                hand.total_pot = parse_amount(tm2.group("amt"))
                continue
            bm = _BOARD_RE.match(line)
            if bm:
                b = bm.group("cards").split()
                if len(b) >= len(hand.board):
                    hand.board = b
                continue
            ssm = _SUMMARY_SEAT_RE.match(line)
            if ssm:
                hand.shown.setdefault(ssm.group("name"), ssm.group("cards"))
                continue
            continue
        dm = _DEALT_RE.match(line)
        if dm:
            if dm.group("name") == hero:
                hand.hero_cards = dm.group("cards")
            hand.shown.setdefault(dm.group("name"), dm.group("cards"))
            continue
        cm = _COLLECTED_RE.match(line)
        if cm and cm.group("name") in committed_street:
            amt = parse_amount(cm.group("amt"))
            hand.collected.append((cm.group("name"), amt, cm.group("pot")))
            hand.player(cm.group("name")).collected += amt
            continue
        shm = _SHOWS_RE.match(line)
        if shm and shm.group("name") in committed_street:
            hand.shown[shm.group("name")] = shm.group("cards")
            continue
        if action_re is None:
            action_re = _build_action_re(names)
        am = action_re.match(line)
        if am:
            pname = am.group("name")
            verb = am.group("verb")
            player = hand.player(pname)
            stack_before = player.stack_start - player.committed
            pot_before = sum(p.committed for p in hand.players)
            max_street = max(committed_street.values()) if committed_street else 0
            to_call = min(max(0, max_street - committed_street[pname]), stack_before)
            amount = 0
            to_amount = committed_street[pname]
            atype = verb
            if verb == "posts small blind":
                atype, amount = "post_sb", parse_amount(am.group("a"))
                to_amount = committed_street[pname] + amount
                sb_poster = pname
            elif verb == "posts big blind":
                atype, amount = "post_bb", parse_amount(am.group("a"))
                to_amount = committed_street[pname] + amount
                bb_poster = pname
            elif verb == "posts dead blind":
                atype, amount = "post_dead", parse_amount(am.group("a"))
                to_amount = committed_street[pname]
            elif verb == "posts ante":
                atype, amount = "post_ante", parse_amount(am.group("a"))
                to_amount = committed_street[pname]
            elif verb == "folds":
                atype = "fold"
                player.folded_street = street if street in ("preflop", "flop", "turn", "river") else "preflop"
            elif verb == "checks":
                atype = "check"
            elif verb == "calls":
                atype = "call"
                amount = parse_amount(am.group("a")) if am.group("a") else to_call
                amount = min(amount, stack_before)
                to_amount = committed_street[pname] + amount
            elif verb == "bets":
                atype = "bet"
                amount = min(parse_amount(am.group("a")), stack_before)
                to_amount = committed_street[pname] + amount
            elif verb == "raises":
                atype = "raise"
                if am.group("b") is not None:
                    to_amount = parse_amount(am.group("b"))
                    amount = to_amount - committed_street[pname]
                else:
                    amount = parse_amount(am.group("a"))
                    to_amount = committed_street[pname] + amount
                if amount > stack_before:
                    amount = stack_before
                    to_amount = committed_street[pname] + amount
            is_allin = bool(am.group("allin")) or (amount > 0 and amount >= stack_before)
            if atype in ("post_ante", "post_dead"):
                player.committed += amount
            else:
                player.committed += amount
                committed_street[pname] = to_amount
            if is_allin:
                player.is_allin = True
            cur_street = street if street in ("preflop", "flop", "turn", "river") else "preflop"
            hand.actions.append(Action(street=cur_street, ord=order, player=pname, type=atype, amount=amount,
                                       to_amount=to_amount, pot_before=pot_before, to_call=to_call,
                                       stack_before=stack_before, is_allin=is_allin))
            order += 1
            continue
        # ligne inconnue : tolérée, mémorisée
        if line.strip() and not line.startswith("Seat "):
            hand.warnings.append(line[:80])

    # positions
    _assign_positions(hand, sb_poster, bb_poster)
    # cartes montrées → joueurs
    for p in hand.players:
        if p.name in hand.shown:
            p.cards = hand.shown[p.name]
    if hand.total_pot == 0:
        hand.total_pot = sum(p.committed for p in hand.players)
    # contrôle « 0 écart avec les pots réels »
    committed = sum(p.committed for p in hand.players)
    collected = sum(p.collected for p in hand.players)
    if committed != collected:
        hand.warnings.append(f"écart pot : engagé {committed} ≠ ramassé {collected}")
    if hand.total_pot and hand.total_pot != committed:
        hand.warnings.append(f"écart Total pot : {hand.total_pot} ≠ engagé {committed}")
    return hand


def _build_action_re(names: list[str]) -> re.Pattern:
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.compile(
        rf"^(?P<name>{alt}) (?P<verb>posts small blind|posts big blind|posts ante|posts dead blind|folds|checks|calls|bets|raises)"
        r"(?: (?P<a>[\d.,kKmM]+))?(?: to (?P<b>[\d.,kKmM]+))?(?P<allin> and is all-in)?\s*$"
    )


def _assign_positions(hand: Hand, sb_poster: Optional[str], bb_poster: Optional[str]) -> None:
    for p in hand.players:
        if p.name == sb_poster:
            p.position = "SB"
        elif p.name == bb_poster:
            p.position = "BB"
        else:
            p.position = "BTN"
    if hand.heads_up:
        # en tête-à-tête le bouton poste la petite blinde
        for p in hand.players:
            if p.position == "BTN":
                p.position = "SB"
    # 3 joueurs sans SB posté (SB éliminé au coup précédent → « dead button ») : le bouton est le siège indiqué
    if not sb_poster and not hand.heads_up:
        for p in hand.players:
            if p.seat == hand.button_seat and p.position == "BB":
                pass


def parse_history_text(text: str, hero: Optional[str] = None, source: str = "") -> Tournament:
    if not hero or hero == "auto":
        hero = detect_hero(text) or HERO_DEFAULT
    blocks = _split_hands(text)
    if not blocks:
        raise ParseError(f"aucune main dans {source or 'le texte'}")
    hands: list[Hand] = []
    for i, block in enumerate(blocks, 1):
        try:
            hands.append(_parse_hand(block, hero, i))
        except ParseError:
            raise
        except Exception as exc:  # pragma: no cover - tolérance
            raise ParseError(f"{source} main {i} : {exc}") from exc
    first = hands[0]
    tid = first.tournament_id or tournament_id_from_name(source) or 0
    for h in hands:
        h.tournament_id = tid
    t = Tournament(id=tid, name=first.tournament_name, buyin=first.buyin, fee=first.fee, hero=hero, hands=hands,
                   source_file=source)
    return t


def parse_history_file(path: Path, hero: Optional[str] = None) -> Tournament:
    return parse_history_text(read_text(path), hero=hero, source=path.name)


# ----------------------------------------------------------------------------------------------------------------
# résumé
# ----------------------------------------------------------------------------------------------------------------
def parse_summary_text(text: str, source: str = "") -> TournamentSummary:
    def grab(pattern: str, default: str = "") -> str:
        m = re.search(pattern, text, re.M)
        return m.group(1).strip() if m else default

    head = grab(r"^Winamax Poker - Tournament summary : (.+)$")
    tid = tournament_id_from_name(head) or tournament_id_from_name(source) or 0
    name = re.sub(r"\(\d+\)\s*$", "", head).strip()
    buy_text = grab(r"^Buy-In : (.+)$", "0€ + 0€")
    buyin, fee = parse_buyin(buy_text)
    registered = int(grab(r"^Registered players : (\d+)", "3") or 3)
    prize = parse_money(grab(r"^Prizepool : (.+)$", "0€"))
    levels_raw = grab(r"Levels : \[(.*)\]", "")
    levels: list[tuple[int, int, int]] = []
    for item in levels_raw.split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split(":")
        try:
            sb, bb = parts[0].split("-")
            ante = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            levels.append((int(sb), int(bb), ante))
        except ValueError:
            continue
    started = grab(r"^Tournament started (\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) UTC", "")
    played = grab(r"^You played (.+)$", "")
    secs: Optional[int] = None
    if played:
        mm = re.search(r"(\d+)min", played)
        ss = re.search(r"(\d+)s", played)
        hh = re.search(r"(\d+)h", played)
        secs = (int(hh.group(1)) * 3600 if hh else 0) + (int(mm.group(1)) * 60 if mm else 0) + (int(ss.group(1)) if ss else 0)
    place_txt = grab(r"^You finished in (\d+)", "")
    won = parse_money(grab(r"^You won (.+)$", "0€"))
    return TournamentSummary(
        tournament_id=tid, name=name, player=grab(r"^Player : (.+)$"), buyin=buyin, fee=fee, registered=registered,
        prize_pool=prize, levels=levels, started_at=parse_ts(started) if started else None, played_seconds=secs,
        place=int(place_txt) if place_txt else None, won_eur=won, mode=grab(r"^Mode : (.+)$"), type=grab(r"^Type : (.+)$"),
        speed=grab(r"^Speed : (.+)$"), source_file=source,
    )


def parse_summary_file(path: Path) -> TournamentSummary:
    return parse_summary_text(read_text(path), source=path.name)


# ----------------------------------------------------------------------------------------------------------------
# chargement d'un dossier / zip et conventions
# ----------------------------------------------------------------------------------------------------------------
def is_summary_name(name: str) -> bool:
    return name.endswith("_summary.txt")


def is_history_name(name: str) -> bool:
    return name.endswith(".txt") and not is_summary_name(name)


def load_exclusions(path: Optional[Path] = None) -> dict:
    p = path or (CONFIG_DIR / "exclusions.yaml")
    if not p.exists():
        return {"overrides": {}, "hero": None}
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    data.setdefault("overrides", {})
    data.setdefault("hero", None)
    if data["hero"] in ("auto", ""):
        data["hero"] = None
    return data


def apply_conventions(t: Tournament, overrides: Optional[dict] = None) -> Tournament:
    """Applique les conventions d'import (5.1) : freeroll / non-Expresso ignorés ; sans résumé et éliminé →
    défaite comptée ; coupée (héros encore en jeu) → hors totaux, mains analysées ; overrides par identifiant."""
    overrides = overrides or {}
    t.truncated = False
    t.excluded = False
    t.ignored = False
    t.exclusion_reason = ""
    if not t.is_expresso:
        t.ignored, t.exclusion_reason = True, "tournoi non Expresso"
    elif t.is_freeroll:
        t.ignored, t.exclusion_reason = True, "freeroll"
    elif not t.has_summary:
        if t.hero_eliminated_in_file:
            t.exclusion_reason = "sans résumé, héros éliminé → défaite comptée"
        elif t.hero_won_in_file:
            t.exclusion_reason = "sans résumé, héros vainqueur dans le fichier → victoire sans gain connu"
            t.truncated = True
            t.excluded = True
        else:
            t.truncated, t.excluded = True, True
            t.exclusion_reason = "fichier coupé (héros encore en jeu, pas de résumé) → hors totaux, mains analysées"
    else:
        if not (t.hero_eliminated_in_file or t.hero_won_in_file):
            t.truncated = True
            t.exclusion_reason = "historique incomplet mais résumé présent → résultat du résumé"
    ov = overrides.get(t.id) or overrides.get(str(t.id))
    if ov:
        treat = str(ov.get("treat_as", "")).lower()
        t.treat_as = treat
        if treat == "loss":
            t.excluded, t.ignored = False, False
            t.exclusion_reason = "override : comptée comme défaite"
        elif treat == "excluded":
            t.excluded, t.ignored = True, False
            t.exclusion_reason = "override : hors totaux, mains analysées"
        elif treat == "ignore":
            t.ignored = True
            t.exclusion_reason = "override : ignorée"
        elif treat == "count":
            t.excluded, t.ignored = False, False
            t.exclusion_reason = "override : comptée"
    return t


def _iter_files_dir(folder: Path) -> Iterable[tuple[str, str]]:
    for p in sorted(folder.rglob("*.txt")):
        if "__MACOSX" in p.parts or p.name.startswith("._"):
            continue
        yield p.name, read_text(p)


def _iter_files_zip(zpath: Path) -> Iterable[tuple[str, str]]:
    with zipfile.ZipFile(zpath) as z:
        for info in sorted(z.infolist(), key=lambda i: i.filename):
            name = Path(info.filename).name
            if info.is_dir() or not name.endswith(".txt") or "__MACOSX" in info.filename or name.startswith("._"):
                continue
            data = z.read(info)
            for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
                try:
                    text = data.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                text = data.decode("utf-8", errors="replace")
            yield name, text


def load_source(source: Path, hero: Optional[str] = None, exclusions: Optional[dict] = None,
                errors: Optional[list[str]] = None) -> list[Tournament]:
    """Charge un zip ou un dossier : apparie historiques et résumés, applique les conventions."""
    source = Path(source)
    exclusions = exclusions if exclusions is not None else load_exclusions()
    hero = hero or exclusions.get("hero") or None          # None : détecté dans chaque fichier (« Dealt to <pseudo> »)
    errors = errors if errors is not None else []
    if source.is_dir():
        files = list(_iter_files_dir(source))
    elif source.suffix.lower() == ".zip":
        files = list(_iter_files_zip(source))
    elif source.is_file():
        files = [(source.name, read_text(source))]
        sibling = source.with_name(source.name.replace(".txt", "_summary.txt"))
        if sibling.exists():
            files.append((sibling.name, read_text(sibling)))
    else:
        raise FileNotFoundError(source)
    summaries: dict[int, TournamentSummary] = {}
    histories: dict[int, Tournament] = {}
    for name, text in files:
        try:
            if is_summary_name(name):
                s = parse_summary_text(text, source=name)
                if s.tournament_id:
                    summaries[s.tournament_id] = s
            elif is_history_name(name):
                if not text.lstrip().startswith("Winamax Poker"):
                    continue
                t = parse_history_text(text, hero=hero, source=name)
                if t.id in histories:
                    # même tournoi en double (deux exports) : garder le plus complet
                    if len(t.hands) > len(histories[t.id].hands):
                        histories[t.id] = t
                else:
                    histories[t.id] = t
        except ParseError as exc:
            errors.append(f"{name} : {exc}")
    out: list[Tournament] = []
    for tid, t in histories.items():
        t.summary = summaries.get(tid)
        apply_conventions(t, exclusions.get("overrides", {}))
        out.append(t)
    out.sort(key=lambda t: t.started_at)
    return out


def load_directory(folder: Path, hero: Optional[str] = None) -> list[Tournament]:
    return load_source(folder, hero=hero)
