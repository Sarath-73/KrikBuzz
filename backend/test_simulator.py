from simulator import apply_wicket, format_overs
from main import points_for_prediction
from models import Inning


def test_format_overs():
    assert format_overs(0) == "0.0"
    assert format_overs(5) == "0.5"
    assert format_overs(6) == "1.0"
    assert format_overs(50) == "8.2"


def test_prediction_scoring():
    assert points_for_prediction("0-5", "0-5") == 10
    assert points_for_prediction("0-5", "6-10") == 3
    assert points_for_prediction("0-5", "11+") == 0


def test_wickets_never_exceed_ten():
    inning = Inning(
        match_id="demo",
        innings_number=1,
        batting_team="India XI",
        bowling_team="Australia XI",
        runs=145,
        wickets=9,
        legal_balls=50,
    )

    assert apply_wicket(inning, True) is True
    assert inning.wickets == 10
    assert apply_wicket(inning, True) is False
