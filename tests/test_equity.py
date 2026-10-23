"""V11 / §6.1 — Équité : AA vs KK ≈ 81–82 % ; AKs vs 22 ≈ 50 % ; couleur vs brelan au turn = exactement 34/44 ;
classes de mains."""
import pytest

from core.equity import HAND_CLASSES, class_combos, class_index, equity_multi, equity_vs_range, hand_class, preflop_matrix


def test_hand_classes_are_169_canonical():
    assert len(HAND_CLASSES) == 169 and len(set(HAND_CLASSES)) == 169
    assert HAND_CLASSES[0] == "AA" and HAND_CLASSES[1] == "AKs"
    assert sum(class_combos(c) for c in HAND_CLASSES) == 1326
    assert class_combos("AA") == 6 and class_combos("AKs") == 4 and class_combos("AKo") == 12
    assert class_index("AKo") == HAND_CLASSES.index("AKo")


@pytest.mark.parametrize("cards, expected", [("Ah Kd", "AKo"), ("7s 7d", "77"), ("Ts 9s", "T9s"), ("2c Ac", "A2s"),
                                             ("Kd Ah", "AKo"), ("5h 4h", "54s")])
def test_hand_class(cards, expected):
    assert hand_class(cards) == expected


def test_aa_vs_kk_about_82_pct():
    eq = equity_multi(["Ah Ad", "Kh Kd"])[0]
    assert 0.80 <= eq <= 0.83
    m = preflop_matrix()
    assert 0.81 <= m[class_index("AA")][class_index("KK")] <= 0.83


def test_aks_vs_22_coinflip():
    eq = equity_multi(["Ah Kh", "2s 2c"])[0]
    assert 0.47 <= eq <= 0.52
    m = preflop_matrix()
    assert 0.48 <= m[class_index("AKs")][class_index("22")] <= 0.52


def test_flush_vs_set_on_turn_is_exactly_34_of_44():
    # héros couleur à l'As, adversaire brelan de 9 : 10 cartes (Q Q Q 7 7 7 2 2 2 9h) remplissent, 44 rivers possibles
    eq = equity_multi(["Ah Kh", "9s 9c"], ["Qh", "7h", "2h", "9d"])
    assert eq[0] == pytest.approx(34 / 44, abs=1e-12)
    assert eq[1] == pytest.approx(10 / 44, abs=1e-12)


def test_equity_vs_range_postflop_is_exact_and_preflop_reasonable():
    # sur le même tableau, contre la seule main 99 la range se réduit à 9s9c : même 34/44
    assert equity_vs_range("Ah Kh", "99", ["Qh", "7h", "2h", "9d"]) == pytest.approx(34 / 44, abs=1e-12)
    assert 0.80 <= equity_vs_range("Ah Ad", "KK") <= 0.84


def test_preflop_matrix_shape_and_symmetry():
    m = preflop_matrix()
    assert m.shape == (169, 169)
    i, j = class_index("AKs"), class_index("QQ")
    assert m[i][j] + m[j][i] == pytest.approx(1.0, abs=1e-9)
    assert m[i][i] == 0.5
