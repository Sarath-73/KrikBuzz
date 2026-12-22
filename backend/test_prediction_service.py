from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base
from models import Ball, Inning, Match, Prediction
from prediction_service import (
    PredictionConflict,
    prediction_points,
    submit_prediction,
    score_completed_over,
)


def make_prediction_database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine)


def seed_open_over(Session):
    session = Session()
    match = Match(
        id="test",
        name="Test Match",
        team_a="India XI",
        team_b="Australia XI",
        venue="Test Stadium",
        format="T20",
        status="live",
    )
    session.add(match)
    session.flush()
    inning = Inning(
        match_id="test",
        innings_number=1,
        batting_team="India XI",
        bowling_team="Australia XI",
        runs=145,
        wickets=2,
        legal_balls=48,
        is_current=True,
    )
    session.add(inning)
    session.commit()
    session.close()
    return inning


def test_duplicate_prediction_and_locked_over():
    engine, Session = make_prediction_database()
    session = Session()
    seed_open_over(Session)

    first = submit_prediction(session, "test", 101, "6-10")
    assert first.bucket == "6-10"
    assert first.locked is True

    try:
        submit_prediction(session, "test", 101, "11+")
        assert False, "Duplicate prediction should be rejected"
    except PredictionConflict:
        pass

    inning = session.query(Inning).filter(Inning.match_id == "test").first()
    inning.legal_balls = 49
    session.commit()

    try:
        submit_prediction(session, "test", 102, "0-5")
        assert False, "Prediction after over start should be rejected"
    except PredictionConflict as exc:
        assert "locked" in str(exc)

    session.close()
    engine.dispose()


def test_concurrent_predictions_allow_only_one():
    with TemporaryDirectory() as directory:
        database_path = Path(directory) / "predictions.db"
        engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False, "timeout": 5},
        )
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)
        seed_open_over(Session)

        def submit(bucket):
            session = Session()
            try:
                submit_prediction(session, "test", 201, bucket)
                return "accepted"
            except PredictionConflict:
                return "rejected"
            finally:
                session.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, ["0-5", "11+"]))

        assert results.count("accepted") == 1
        assert results.count("rejected") == 1
        engine.dispose()


def test_exact_adjacent_and_incorrect_prediction_scoring():
    engine, Session = make_prediction_database()
    session = Session()
    seed_open_over(Session)

    inning = session.query(Inning).filter(Inning.match_id == "test").first()
    for ball_number in range(1, 7):
        runs = 0 if ball_number < 6 else 1
        session.add(
            Ball(
                match_id="test",
                inning_id=inning.id,
                sequence=ball_number,
                over_number=9,
                ball_number=ball_number,
                runs=runs,
                is_wicket=False,
                is_wide=False,
                is_no_ball=False,
                is_legal=True,
                batsman="Rohit Sharma",
                bowler="Mitchell Starc",
                commentary="Test delivery",
            )
        )
    session.commit()

    predictions = []
    for user_id, bucket in ((301, "0-5"), (302, "6-10"), (303, "11+")):
        prediction = Prediction(
            match_id="test",
            inning_id=inning.id,
            user_id=user_id,
            over_number=9,
            bucket=bucket,
            locked=True,
        )
        session.add(prediction)
        predictions.append(prediction)
    session.commit()

    score_completed_over(session, "test", inning, 9)

    points = {prediction.user_id: prediction.points for prediction in predictions}
    assert points == {301: 10, 302: 3, 303: 0}

    score_completed_over(session, "test", inning, 9)
    session.refresh(predictions[0])
    assert predictions[0].scored is True
    assert predictions[0].points == 10
    session.close()
    engine.dispose()


def test_incomplete_over_is_not_scored():
    engine, Session = make_prediction_database()
    session = Session()
    seed_open_over(Session)

    inning = session.query(Inning).filter(Inning.match_id == "test").first()
    for ball_number in range(1, 6):
        session.add(
            Ball(
                match_id="test",
                inning_id=inning.id,
                sequence=ball_number,
                over_number=9,
                ball_number=ball_number,
                runs=1,
                is_wicket=False,
                is_wide=False,
                is_no_ball=False,
                is_legal=True,
                batsman="Rohit Sharma",
                bowler="Mitchell Starc",
                commentary="Test delivery",
            )
        )
    prediction = Prediction(
        match_id="test",
        inning_id=inning.id,
        user_id=401,
        over_number=9,
        bucket="6-10",
        locked=True,
    )
    session.add(prediction)
    session.commit()

    score_completed_over(session, "test", inning, 9)
    session.refresh(prediction)
    assert prediction.scored is False
    assert prediction.points == 0
    session.close()
    engine.dispose()


def test_invalid_bucket_and_point_helpers():
    try:
        prediction_points("0-5", "invalid")
        assert False
    except KeyError:
        pass

    assert prediction_points("0-5", "0-5") == 10
    assert prediction_points("0-5", "6-10") == 3
    assert prediction_points("0-5", "11+") == 0


def test_completed_innings_reject_new_predictions():
    engine, Session = make_prediction_database()

    for innings_wickets, innings_balls in ((10, 72), (8, 120)):
        session = Session()
        match = Match(
            id=f"transition-{innings_wickets}",
            name="Transition Match",
            team_a="India XI",
            team_b="Australia XI",
            venue="Test Stadium",
            format="T20",
            status="live",
        )
        session.add(match)
        session.flush()
        session.add(
            Inning(
                match_id=match.id,
                innings_number=1,
                batting_team="India XI",
                bowling_team="Australia XI",
                runs=150,
                wickets=innings_wickets,
                legal_balls=innings_balls,
                is_current=True,
            )
        )
        session.commit()

        try:
            submit_prediction(session, match.id, 501, "6-10")
            assert False, "Completed innings should reject predictions"
        except PredictionConflict as exc:
            assert "innings" in str(exc).lower() or "complete" in str(exc).lower()

        session.close()

    engine.dispose()
