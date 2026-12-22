import asyncio
import random

from sqlalchemy import select

from connection_manager import manager
from database import SessionLocal
from models import Ball, Inning, Match, Prediction, PredictionScore
from ai import generate_ball_commentary
from prediction_service import score_completed_over


OUTCOMES = [
    (0, False, False, False),
    (0, False, False, False),
    (1, False, False, False),
    (1, False, False, False),
    (2, False, False, False),
    (3, False, False, False),
    (4, False, False, False),
    (4, False, False, False),
    (6, False, False, False),
    (0, True, False, False),
    (0, False, True, False),
    (0, False, False, True),
]

BATSMEN = ["Rohit Sharma", "Virat Kohli", "Shubman Gill", "Suryakumar Yadav"]
BOWLERS = ["Mitchell Starc", "Pat Cummins", "Adam Zampa", "Josh Hazlewood"]


def format_overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def apply_wicket(inning: Inning, wicket: bool) -> bool:
    if wicket and inning.wickets < 10:
        inning.wickets += 1
        return True
    return False


def make_commentary(runs: int, wicket: bool, wide: bool, no_ball: bool) -> str:
    if wicket:
        return "Caught in the deep. A wicket falls."
    if wide:
        return "Wide ball down leg side."
    if no_ball:
        return "No ball called. The batter gets a free hit."
    if runs == 6:
        return "Six! Cleanly struck over the boundary."
    if runs == 4:
        return "Four! Nicely timed into the gap."
    if runs == 0:
        return "No run. Tidy fielding stops the ball."
    return f"{runs} run{'s' if runs != 1 else ''} added."


async def enrich_ball_commentary(
    match_id: str,
    sequence: int,
    ball_data: dict,
) -> None:
    try:
        commentary = await generate_ball_commentary(ball_data)
    except Exception:
        from ai import deterministic_ball_commentary
        commentary = deterministic_ball_commentary(ball_data)
    with SessionLocal() as db:
        ball = (
            db.query(Ball)
            .where(
                Ball.match_id == match_id,
                Ball.sequence == sequence,
            )
            .first()
        )
        if ball is None:
            return
        ball.ai_commentary = commentary
        db.commit()

    await manager.broadcast(
        match_id,
        {
            "type": "ai_commentary",
            "sequence": sequence,
            "ai_commentary": commentary,
        },
    )

async def generate_one_ball(match_id: str = "demo") -> dict | None:
    with SessionLocal() as db:
        match = db.execute(select(Match).where(Match.id == match_id)).scalar_one_or_none()
        if match is None:
            return None

        inning = db.execute(
            select(Inning)
            .where(Inning.match_id == match_id, Inning.is_current == True)
            .with_for_update()
        ).scalar_one_or_none()
        if inning is None:
            return None

        if inning.wickets >= 10 or inning.legal_balls >= 120:
            inning.is_current = False
            next_number = inning.innings_number + 1
            batting_team = (
                match.team_b
                if inning.batting_team == match.team_a
                else match.team_a
            )
            bowling_team = (
                match.team_a
                if inning.batting_team == match.team_a
                else match.team_b
            )
            db.add(
                Inning(
                    match_id=match_id,
                    innings_number=next_number,
                    batting_team=batting_team,
                    bowling_team=bowling_team,
                    runs=0,
                    wickets=0,
                    legal_balls=0,
                    is_current=True,
                )
            )
            db.commit()
            return None

        max_sequence = db.execute(
            select(Ball.sequence)
            .where(Ball.match_id == match_id)
            .order_by(Ball.sequence.desc())
            .limit(1)
        ).scalar_one_or_none()
        sequence = (max_sequence or 0) + 1

        runs, wicket, wide, no_ball = random.choice(OUTCOMES)
        wicket = apply_wicket(inning, wicket) if inning.wickets < 10 else False
        legal_balls_before = inning.legal_balls
        is_legal = not wide and not no_ball
        over_number = (legal_balls_before // 6) + 1
        ball_number = (legal_balls_before % 6) + 1

        inning.runs += runs + (1 if wide or no_ball else 0)
        if is_legal:
            inning.legal_balls += 1

        completed_over = None
        if (
            is_legal
            and legal_balls_before % 6 == 5
        ):
            completed_over = (legal_balls_before // 6) + 1

        ball = Ball(
            match_id=match_id,
            inning_id=inning.id,
            sequence=sequence,
            over_number=over_number,
            ball_number=ball_number,
            runs=runs + (1 if wide or no_ball else 0),
            is_wicket=wicket,
            is_wide=wide,
            is_no_ball=no_ball,
            is_legal=is_legal,
            batsman=random.choice(BATSMEN),
            bowler=random.choice(BOWLERS),
            commentary=make_commentary(runs, wicket, wide, no_ball),
            ai_commentary=None,
        )
        db.add(ball)
        db.commit()
        db.refresh(ball)

        if completed_over is not None:
            score_completed_over(db, match_id, inning, completed_over)

        payload = {
            "sequence": ball.sequence,
            "over_number": ball.over_number,
            "ball_number": ball.ball_number,
            "runs": ball.runs,
            "is_wicket": ball.is_wicket,
            "is_wide": ball.is_wide,
            "is_no_ball": ball.is_no_ball,
            "is_legal": ball.is_legal,
            "batsman": ball.batsman,
            "bowler": ball.bowler,
            "commentary": ball.commentary,
            "ai_commentary": ball.ai_commentary,
            "score": {
                "runs": inning.runs,
                "wickets": inning.wickets,
                "overs": format_overs(inning.legal_balls),
                "run_rate": round(
                    inning.runs / (inning.legal_balls / 6),
                    2,
                ) if inning.legal_balls else 0.0,
            },
        }

    await manager.broadcast(match_id, payload)
    asyncio.create_task(
        enrich_ball_commentary(
            match_id,
            ball.sequence,
            {
                "runs": ball.runs,
                "is_wicket": ball.is_wicket,
                "is_wide": ball.is_wide,
                "is_no_ball": ball.is_no_ball,
                "batsman": ball.batsman,
                "bowler": ball.bowler,
            },
        )
    )
    return payload


async def demo_match_loop():
    await asyncio.sleep(1)
    while True:
        await generate_one_ball("demo")
        await asyncio.sleep(3)
