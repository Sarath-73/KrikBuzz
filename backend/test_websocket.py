from fastapi.testclient import TestClient

from database import SessionLocal
from main import app
from models import Ball, Inning, Match


def seed_socket_match(match_id: str, ball_sequences: list[int]):
    with SessionLocal() as db:
        db.query(Ball).filter(Ball.match_id == match_id).delete()
        db.query(Inning).filter(Inning.match_id == match_id).delete()
        db.query(Match).filter(Match.id == match_id).delete()
        db.commit()

        match = Match(
            id=match_id,
            name="Socket Test Match",
            team_a="India XI",
            team_b="Australia XI",
            venue="Test Stadium",
            format="T20",
            status="live",
        )
        db.add(match)
        db.flush()
        inning = Inning(
            match_id=match_id,
            innings_number=1,
            batting_team="India XI",
            bowling_team="Australia XI",
            runs=20,
            wickets=1,
            legal_balls=12,
            is_current=True,
        )
        db.add(inning)
        db.flush()

        for sequence in ball_sequences:
            db.add(
                Ball(
                    match_id=match_id,
                    inning_id=inning.id,
                    sequence=sequence,
                    over_number=sequence // 6 + 1,
                    ball_number=sequence % 6 + 1,
                    runs=sequence % 7,
                    is_wicket=False,
                    is_wide=False,
                    is_no_ball=False,
                    is_legal=True,
                    batsman="Rohit Sharma",
                    bowler="Mitchell Starc",
                    commentary=f"Delivery {sequence}",
                )
            )
        db.commit()


def cleanup_socket_match(match_id: str):
    with SessionLocal() as db:
        db.query(Ball).filter(Ball.match_id == match_id).delete()
        db.query(Inning).filter(Inning.match_id == match_id).delete()
        db.query(Match).filter(Match.id == match_id).delete()
        db.commit()


def receive_json_messages(websocket, expected_count: int):
    messages = []
    for _ in range(expected_count):
        messages.append(websocket.receive_json())
    return messages


def test_historical_replay_is_ordered():
    match_id = "ws-replay"
    seed_socket_match(match_id, [1, 2, 3])
    try:
        with TestClient(app) as client:
            with client.websocket_connect(
                f"/ws?matchId={match_id}&since=1"
            ) as websocket:
                start = websocket.receive_json()
                balls = receive_json_messages(websocket, 2)
                end = websocket.receive_json()

        assert start["type"] == "replay_start"
        assert [ball["sequence"] for ball in balls] == [2, 3]
        assert end["type"] == "replay_end"
    finally:
        cleanup_socket_match(match_id)


def test_reconnect_without_missed_balls():
    match_id = "ws-no-missed"
    seed_socket_match(match_id, [1, 2])
    try:
        with TestClient(app) as client:
            with client.websocket_connect(
                f"/ws?matchId={match_id}&since=2"
            ) as websocket:
                start = websocket.receive_json()
                end = websocket.receive_json()

        assert start["type"] == "replay_start"
        assert start["ball_count"] == 0
        assert end["type"] == "replay_end"
    finally:
        cleanup_socket_match(match_id)


def test_multiple_clients_receive_same_replay():
    match_id = "ws-multiple"
    seed_socket_match(match_id, [1, 2])
    try:
        with TestClient(app) as client:
            with client.websocket_connect(
                f"/ws?matchId={match_id}&since=0"
            ) as first:
                first_start = first.receive_json()
                first_ball_1 = first.receive_json()
                first_ball_2 = first.receive_json()
                first_end = first.receive_json()

            with client.websocket_connect(
                f"/ws?matchId={match_id}&since=0"
            ) as second:
                second_start = second.receive_json()
                second_ball_1 = second.receive_json()
                second_ball_2 = second.receive_json()
                second_end = second.receive_json()

        first_sequences = [
            first_ball_1["sequence"],
            first_ball_2["sequence"],
        ]
        second_sequences = [
            second_ball_1["sequence"],
            second_ball_2["sequence"],
        ]
        assert first_sequences == [1, 2]
        assert second_sequences == [1, 2]
        assert first_start["type"] == "replay_start"
        assert second_start["type"] == "replay_start"
        assert first_end["type"] == "replay_end"
        assert second_end["type"] == "replay_end"
    finally:
        cleanup_socket_match(match_id)
