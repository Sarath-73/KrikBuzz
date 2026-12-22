from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import FlushError
from sqlalchemy.orm import Session

from models import Ball, Inning, Prediction, PredictionScore


BUCKET_INDEX = {"0-5": 0, "6-10": 1, "11+": 2}


class PredictionConflict(Exception):
    pass


def runs_bucket(runs: int) -> str:
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def prediction_points(predicted: str, actual: str) -> int:
    distance = abs(BUCKET_INDEX[predicted] - BUCKET_INDEX[actual])
    if distance == 0:
        return 10
    if distance == 1:
        return 3
    return 0


def submit_prediction(
    db: Session,
    match_id: str,
    user_id: int,
    bucket: str,
) -> Prediction:
    if bucket not in BUCKET_INDEX:
        raise PredictionConflict("Invalid prediction bucket")

    inning = (
        db.execute(
            select(Inning)
            .where(
                Inning.match_id == match_id,
                Inning.is_current == True,
            )
            .with_for_update()
        )
        .scalar_one_or_none()
    )
    if inning is None:
        raise PredictionConflict("Current innings not found")
    if inning.wickets >= 10 or inning.legal_balls >= 120:
        raise PredictionConflict("The innings is complete")
    if inning.legal_balls % 6 != 0:
        raise PredictionConflict("Predictions are locked once the over has started")

    over_number = (inning.legal_balls // 6) + 1
    existing = (
        db.execute(
            select(Prediction)
            .where(
                Prediction.match_id == match_id,
                Prediction.inning_id == inning.id,
                Prediction.over_number == over_number,
                Prediction.user_id == user_id,
            )
            .with_for_update()
        )
        .scalar_one_or_none()
    )
    if existing:
        raise PredictionConflict("One prediction is allowed per user for this over")

    prediction = Prediction(
        match_id=match_id,
        inning_id=inning.id,
        user_id=user_id,
        over_number=over_number,
        bucket=bucket,
        locked=True,
    )
    db.add(prediction)
    try:
        db.flush()
        db.commit()
        db.refresh(prediction)
        return prediction
    except (IntegrityError, FlushError):
        db.rollback()
        raise PredictionConflict("One prediction is allowed per user for this over")


def score_completed_over(
    db: Session,
    match_id: str,
    inning: Inning,
    completed_over: int,
) -> None:
    predictions = (
        db.execute(
            select(Prediction)
            .where(
                Prediction.match_id == match_id,
                Prediction.inning_id == inning.id,
                Prediction.over_number == completed_over,
                Prediction.scored == False,
            )
            .with_for_update()
        )
        .scalars()
        .all()
    )
    if not predictions:
        return

    balls = (
        db.execute(
            select(Ball)
            .where(
                Ball.match_id == match_id,
                Ball.inning_id == inning.id,
                Ball.over_number == completed_over,
            )
        )
        .scalars()
        .all()
    )

    legal_balls = [ball for ball in balls if ball.is_legal]
    if len(legal_balls) < 6:
        return

    actual = runs_bucket(sum(ball.runs for ball in balls))

    for prediction in predictions:
        points = prediction_points(prediction.bucket, actual)
        prediction.actual_bucket = actual
        prediction.points = points
        prediction.scored = True
        prediction.locked = True

        score = (
            db.execute(
                select(PredictionScore)
                .where(
                    PredictionScore.match_id == match_id,
                    PredictionScore.user_id == prediction.user_id,
                )
                .with_for_update()
            )
            .scalar_one_or_none()
        )
        if score is None:
            db.add(
                PredictionScore(
                    match_id=match_id,
                    user_id=prediction.user_id,
                    points=points,
                )
            )
        else:
            score.points += points

    db.commit()
