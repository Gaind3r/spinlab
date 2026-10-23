"""V1 — Parser : tournois = fichiers d'historique ; 0 main perdue ; pots par couches = pots réels ;
parties coupées détectées ; sans résumé → défaite ; freeroll exclu ; doublons."""
from datetime import datetime, timezone
from pathlib import Path

import pytest

from core.parser import load_source, parse_history_text, parse_summary_file, apply_conventions
from core.parser.winamax import parse_amount, parse_buyin, parse_history_file


def test_fixtures_count_tournaments_and_hands(fixtures_dir: Path):
    ts = load_source(fixtures_dir)
    assert len(ts) == 3
    by_id = {t.id: t for t in ts}
    assert by_id[1206610705].hand_count == 10
    assert by_id[1197475549].hand_count == 25
    assert by_id[1188818722].hand_count == 25
    assert sum(t.hand_count for t in ts) == 60
    for t in ts:
        assert t.has_summary and t.counted and not t.truncated


def test_fixture_summary_fields(fixtures_dir: Path):
    s = parse_summary_file(fixtures_dir / "20261021_Expresso(1206610705)_real_holdem_no-limit_summary.txt")
    assert s.tournament_id == 1206610705
    assert (s.buyin, s.fee) == (1.86, 0.14)
    assert s.prize_pool == 8.0
    assert s.place == 1 and s.won_eur == 8.0
    assert s.levels[0] == (10, 20, 0) and s.levels[1] == (15, 30, 0)
    assert s.started_at == datetime(2026, 10, 21, 16, 24, 58, tzinfo=timezone.utc)
    assert s.played_seconds == 3 * 60 + 41


def test_fixture_tournament_results(fixtures_dir: Path):
    by_id = {t.id: t for t in load_source(fixtures_dir)}
    t = by_id[1206610705]
    assert t.stake == 2.0 and t.multiplier == 4.0
    assert t.hero_place == 1 and t.hero_result_eur == 6.0
    assert t.hero_result_chips == 1000          # 500 → 1500
    t2 = by_id[1197475549]
    assert t2.stake == 1.0 and t2.hero_place == 3 and t2.hero_result_eur == -1.0
    assert t2.hero_result_chips == -500
    t3 = by_id[1188818722]
    assert t3.stake == 0.5 and t3.hero_place == 1 and t3.hero_result_chips == 1000


def test_pots_match_and_zero_sum(fixtures_dir: Path):
    for t in load_source(fixtures_dir):
        for h in t.hands:
            assert not [w for w in h.warnings if "écart" in w], (h.id, h.warnings)
            assert sum(p.result for p in h.players) == 0
            assert sum(p.committed for p in h.players) == h.total_pot
            layers = h.pot_layers()
            assert sum(l.amount for l in layers) == h.total_pot, h.id
            for l in layers:
                assert l.eligible, h.id


def test_side_pots_are_layered(fixtures_dir: Path):
    by_id = {t.id: t for t in load_source(fixtures_dir)}
    t = by_id[1197475549]
    hands = [h for h in t.hands if any(name == "side pot 1" for _, _, name in h.collected)]
    assert hands, "la fixture doit contenir un side pot"
    h = hands[0]
    layers = h.pot_layers()
    assert len(layers) >= 2
    assert len(layers[0].eligible) >= len(layers[1].eligible)
    main = sum(a for p, a, n in h.collected if n == "main pot")
    side = sum(a for p, a, n in h.collected if n.startswith("side pot"))
    assert layers[0].amount == main and sum(l.amount for l in layers[1:]) == side


def test_positions_and_hero_cards(fixtures_dir: Path):
    by_id = {t.id: t for t in load_source(fixtures_dir)}
    h = by_id[1206610705].hands[0]
    assert h.hero == "Hero" and h.hero_cards
    positions = sorted(p.position for p in h.players)
    assert positions == ["BB", "BTN", "SB"]
    hu = [h for h in by_id[1206610705].hands if h.heads_up]
    assert hu, "la fixture doit contenir du tête-à-tête"
    assert sorted(p.position for p in hu[0].players) == ["BB", "SB"]


def test_actions_accounting(fixtures_dir: Path):
    by_id = {t.id: t for t in load_source(fixtures_dir)}
    h = by_id[1206610705].hands[0]
    a0 = h.actions[0]
    assert a0.type == "post_sb" and a0.pot_before == 0
    for a in h.actions:
        assert a.amount >= 0 and a.to_call >= 0
    total = sum(a.amount for a in h.actions)
    assert total == h.total_pot


def test_truncated_detection(fixtures_dir: Path):
    text = (fixtures_dir / "20261006_Expresso(1197475549)_real_holdem_no-limit.txt").read_text(encoding="utf-8")
    blocks = text.split("\n\n\n")
    cut = "\n\n\n".join(blocks[:8])
    t = parse_history_text(cut, source="cut.txt")
    apply_conventions(t)
    assert t.hand_count == 8
    assert t.truncated and t.excluded and not t.ignored
    assert not t.counted


def test_no_summary_eliminated_counts_as_loss(fixtures_dir: Path):
    text = (fixtures_dir / "20261006_Expresso(1197475549)_real_holdem_no-limit.txt").read_text(encoding="utf-8")
    t = parse_history_text(text, source="x.txt")   # fichier complet, héros éliminé, pas de résumé
    apply_conventions(t)
    assert t.hero_eliminated_in_file
    assert not t.truncated and t.counted
    assert t.hero_place == 3 and t.hero_result_eur == -1.0


def test_freeroll_ignored():
    text = (
        'Winamax Poker - Tournament "Starting Block WiPT" buyIn: 0€ + 0€ level: 1 - HandId: #1-1-1 - Holdem no limit (10/20) - 2026/09/22 16:01:28 UTC\n'
        "Table: 'Starting Block WiPT(1189228653)#0' 6-max (real money) Seat #1 is the button\n"
        "Seat 1: A (1500)\nSeat 2: Hero (1500)\nSeat 3: C (1500)\n*** ANTE/BLINDS ***\nHero posts small blind 10\nC posts big blind 20\n"
        "Dealt to Hero [8c Th]\n*** PRE-FLOP *** \nA folds\nHero folds\nC collected 30 from pot\n*** SUMMARY ***\nTotal pot 30 | No rake\nSeat 3: C (big blind) won 30\n"
    )
    t = parse_history_text(text, source="x.txt")
    apply_conventions(t)
    assert t.ignored and not t.counted and t.is_freeroll


def test_override_forces_convention(fixtures_dir: Path):
    text = (fixtures_dir / "20261006_Expresso(1197475549)_real_holdem_no-limit.txt").read_text(encoding="utf-8")
    t = parse_history_text(text, source="x.txt")
    apply_conventions(t, {1197475549: {"treat_as": "excluded"}})
    assert t.excluded and not t.counted
    apply_conventions(t, {"1197475549": {"treat_as": "ignore"}})
    assert t.ignored


def test_three_number_blinds_and_amount_suffixes():
    assert parse_amount("1.5k") == 1500 and parse_amount("2,5k") == 2500 and parse_amount("1M") == 1_000_000
    assert parse_buyin("0.93€ + 0.07€") == (0.93, 0.07)
    assert parse_buyin("Free") == (0.0, 0.0)
    text = (
        'Winamax Poker - Tournament "Expresso" buyIn: 0.93€ + 0.07€ level: 7 - HandId: #9-1-9 - Holdem no limit (5/25/50) - 2026/09/22 16:01:28 UTC\n'
        "Table: 'Expresso(999)#0' 3-max (real money) Seat #1 is the button\n"
        "Seat 1: A (700)\nSeat 2: Hero (500)\nSeat 3: C (300)\n*** ANTE/BLINDS ***\nA posts ante 5\nHero posts ante 5\nC posts ante 5\n"
        "Hero posts small blind 25\nC posts big blind 50\nDealt to Hero [8c Th]\n*** PRE-FLOP *** \nA folds\nHero folds\nC collected 90 from pot\n"
        "*** SUMMARY ***\nTotal pot 90 | No rake\nSeat 3: C (big blind) won 90\n"
    )
    t = parse_history_text(text, source="x.txt")
    h = t.hands[0]
    assert (h.ante, h.sb, h.bb) == (5, 25, 50)
    assert h.total_pot == 90 and sum(p.result for p in h.players) == 0


def test_cumulative_board_turn_river(fixtures_dir: Path):
    for t in load_source(fixtures_dir):
        for h in t.hands:
            if len(h.board) == 5:
                assert len(set(h.board)) == 5
                break


# ----------------------------------------------------------------------------------------------------------------
# données complètes (sautées sans data/raw)
# ----------------------------------------------------------------------------------------------------------------
CUTOFF_2110 = datetime(2026, 10, 21, 16, 29, 59, tzinfo=timezone.utc)   # 21/10 18h29 heure de Paris


@pytest.mark.fulldata
def test_full_v1_counts(raw_dir: Path):
    errors: list[str] = []
    ts = load_source(raw_dir, errors=errors)
    assert not errors, errors[:5]
    expresso = [t for t in ts if not t.ignored]
    assert len([t for t in ts if t.ignored]) >= 1           # freeroll
    before = [t for t in expresso if t.started_at <= CUTOFF_2110]
    counted = [t for t in before if t.counted]
    hands = sum(t.hand_count for t in before)
    # 813 Expresso au 21/10 18h29 ; 13 385 mains (export de référence) — tolérance ±1 partie, ±0,5 % de mains
    assert abs(len(counted) - 813) <= 1, len(counted)
    assert abs(hands - 13385) / 13385 <= 0.005, hands
    truncated = sorted(t.started_at.strftime("%d/%m") for t in before if t.truncated)
    assert truncated == ["06/10", "13/10", "26/09"], truncated
    no_summary_losses = [t for t in before if not t.has_summary and t.counted]
    assert any(t.started_at.strftime("%d/%m %H:%M") == "20/10 16:23" for t in no_summary_losses)
    for t in no_summary_losses:
        assert t.hero_result_eur == -t.stake


@pytest.mark.fulldata
def test_full_pots_zero_gap(raw_dir: Path):
    ts = load_source(raw_dir)
    bad = [(h.id, h.warnings) for t in ts for h in t.hands if any("écart" in w for w in h.warnings)]
    assert not bad, bad[:5]
    for t in ts:
        for h in t.hands:
            assert sum(l.amount for l in h.pot_layers()) == h.total_pot
            assert sum(p.result for p in h.players) == 0
