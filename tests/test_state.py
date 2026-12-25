"""Build small saves in the game's format and check they are read correctly."""

import base64
from urllib.parse import quote

import pytest
from real_game import BROWSER, RealGame

from cookie_clicker_automation_v1.art import find_art
from cookie_clicker_automation_v1.state import (
    SHADOW,
    SaveError,
    base_cps,
    load_state,
    parse,
)


def write_save(path, cps="746.2", buffs="", cut=None):
    misc = ["0"] * 55
    misc[0], misc[1], misc[2], misc[3] = "117344.25", "437075.5", "3261", "2"
    misc[18], misc[22], misc[25], misc[47], misc[51] = "5", "christmas", "7", "3,4", cps
    buildings = "34,34,24188,1,,0,34;28,28,97745,0,,0,28;" + "0,0,0,0,,0,0;" * 18
    sections = ["2.053", "", "1;2;1798166706328;Bakery;abcde;0", "111", ";".join(misc) + ";",
                buildings, "11100000", "110100", buffs, ""]
    text = quote(base64.b64encode("|".join(sections).encode()).decode() + "!END!")
    path.write_text(text[:cut])
    return path


def test_reads_every_field(tmp_path):
    state = load_state(write_save(tmp_path / "save.cki"))
    assert (state.cookies, state.total_baked) == (117344.25, 437075.5)
    assert (state.cps, state.cps_is_estimate) == (746.2, False)
    assert [b.owned for b in state.buildings[:3]] == [34, 28, 0]
    assert state.buildings[0].level == 1
    assert len(state.buildings) == 20
    assert state.upgrades_unlocked == {0, 1}
    assert state.upgrades_bought == {0}
    assert state.vaulted == {3, 4}
    assert (state.season, state.santa_level) == ("christmas", 5)
    assert (state.golden_clicks, state.big_cookie_clicks) == (2, 3261)
    assert (state.achievements, state.prestige) == (3, 7)
    assert state.saved_at == 1798166706.328


def test_reads_buffs(tmp_path):
    state = load_state(write_save(tmp_path / "save.cki", buffs="0,2310,600,7;9,900,300,3.8,1;"))
    frenzy, building = state.buffs
    assert (frenzy.name, frenzy.power, frenzy.ends_at) == ("Frenzy", 7, state.saved_at + 20)
    assert (building.name, building.power) == ("Building buff", 3.8)


def test_estimates_cps_when_none_is_saved(tmp_path):
    state = load_state(write_save(tmp_path / "save.cki", cps="0"))
    assert state.cps_is_estimate
    assert state.cps == pytest.approx(34 * 0.1 + 28)


def test_building_production_matches_the_game():
    assert [base_cps(i) for i in range(8)] == [0.1, 1, 8, 47, 260, 1400, 7800, 44000]


@pytest.mark.parametrize("cut", [0, 1, 50, 200, -1, -7, -12])
def test_half_written_save(tmp_path, cut):
    with pytest.raises(SaveError):
        load_state(write_save(tmp_path / "save.cki", cut=cut))


@pytest.mark.parametrize("content", ["hello", "aGVsbG8=!END!", "%%%!END!", "é", "NaN|NaN!END!"])
def test_file_that_is_not_a_save(tmp_path, content):
    path = tmp_path / "save.cki"
    path.write_text(content)
    with pytest.raises(SaveError):
        load_state(path)


def test_missing_save(tmp_path):
    with pytest.raises(SaveError):
        load_state(tmp_path / "nothing.cki")


def test_reads_the_players_save():
    path = find_art().parent.parent / "save/save.cki"
    if not path.exists():
        pytest.skip("no save yet")
    state = load_state(path)
    assert len(state.buildings) == 20
    assert state.upgrades_bought <= state.upgrades_unlocked
    assert state.total_baked >= 0


@pytest.mark.skipif(not BROWSER, reason="needs Chromium or Chrome")
def test_counts_only_the_achievements_that_give_milk():
    game = RealGame(0, "x")
    try:
        shadow = game.js("Object.values(Game.AchievementsById).filter(it => !Game.CountsAsAchievementOwned(it.pool)).map(it => it.id)")
        assert set(shadow) == SHADOW
        game.js("for (const id of [0, 1, 2, 70, 78, 597]) Game.AchievementsById[id].won = 1; 1")
        assert parse(game.js("Game.WriteSave(1)")).achievements == 3
    finally:
        game.close()
