import os
import asyncio
import time
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from auth import create_access_token, get_current_user, hash_password, verify_password
from database import Base, SessionLocal, engine, get_db
from models import Ball, ChatMessage, Inning, Match, Prediction, PredictionScore, User
from schemas import AskRequest, AuthResponse, AuthUser, ChatRequest, LoginRequest, PredictionRequest, SignupRequest
from auth import require_admin
from connection_manager import manager
from simulator import demo_match_loop, generate_one_ball
from ai import moderate_chat
from ai import generate_verified_answer
from prediction_service import (
    PredictionConflict,
    prediction_points,
    runs_bucket,
    submit_prediction as reserve_prediction,
)

points_for_prediction = prediction_points

load_dotenv()

_simulator_task = None


@asynccontextmanager
async def lifespan(app):
    global _simulator_task
    del app
    _simulator_task = asyncio.create_task(demo_match_loop())
    try:
        yield
    finally:
        if _simulator_task:
            _simulator_task.cancel()
            try:
                await _simulator_task
            except (asyncio.CancelledError, RuntimeError):
                pass


app = FastAPI(
    title="Krikbuzz Live API",
    version="0.1.0",
    lifespan=lifespan,
)
Base.metadata.create_all(bind=engine)


def seed_demo_match(db: Session):
    match = db.query(Match).filter(Match.id == "demo").first()
    if match:
        return

    match = Match(
        id="demo",
        name="India XI vs Australia XI",
        team_a="India XI",
        team_b="Australia XI",
        venue="Wankhede Stadium, Mumbai",
        format="T20",
        status="live",
    )
    db.add(match)
    db.flush()

    inning = Inning(
        match_id=match.id,
        innings_number=1,
        batting_team="India XI",
        bowling_team="Australia XI",
        runs=145,
        wickets=2,
        legal_balls=50,
        is_current=True,
    )
    db.add(inning)
    db.flush()

    seed_balls = [
        (1, 8, 1, 1, False, "Rohit Sharma", "Mitchell Starc", "Pushed gently through cover for one."),
        (2, 8, 2, 4, False, "Rohit Sharma", "Mitchell Starc", "Cracked through extra cover! Four runs."),
        (3, 8, 3, 0, False, "Rohit Sharma", "Mitchell Starc", "Beaten outside off stump."),
        (4, 8, 4, 6, False, "Rohit Sharma", "Mitchell Starc", "Launched over long-on for six!"),
        (5, 8, 5, 1, False, "Rohit Sharma", "Mitchell Starc", "Worked into the leg side for a single."),
        (6, 8, 6, 0, True, "Shubman Gill", "Mitchell Starc", "Gill is caught at deep square leg."),
    ]

    for sequence, over, ball_number, runs, wicket, batsman, bowler, text in seed_balls:
        db.add(
            Ball(
                match_id=match.id,
                inning_id=inning.id,
                sequence=sequence,
                over_number=over,
                ball_number=ball_number,
                runs=runs,
                is_wicket=wicket,
                is_wide=False,
                is_no_ball=False,
                is_legal=True,
                batsman=batsman,
                bowler=bowler,
                commentary=text,
            )
        )

    db.commit()


with SessionLocal() as startup_db:
    seed_demo_match(startup_db)


chat_timestamps: dict[tuple[str, int], list[float]] = {}


cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "Krikbuzz Live API",
    }


@app.get("/api/matches")
def list_matches(db: Session = Depends(get_db)):
    matches = db.query(Match).order_by(Match.created_at.desc()).all()
    result = []

    for match in matches:
        inning = (
            db.query(Inning)
            .filter(Inning.match_id == match.id, Inning.is_current == True)
            .first()
        )
        if inning:
            overs = inning.legal_balls // 6
            balls = inning.legal_balls % 6
            run_rate = inning.runs / ((overs * 6 + balls) / 6) if inning.legal_balls else 0
            score = {
                "runs": inning.runs,
                "wickets": inning.wickets,
                "overs": f"{overs}.{balls}",
                "run_rate": round(run_rate, 2),
            }
        else:
            score = {"runs": 0, "wickets": 0, "overs": "0.0", "run_rate": 0.0}

        result.append(
            {
                "id": match.id,
                "name": match.name,
                "team_a": match.team_a,
                "team_b": match.team_b,
                "venue": match.venue,
                "format": match.format,
                "status": match.status,
                "score": score,
            }
        )

    return result


@app.get("/api/matches/{match_id}/balls")
def get_balls(match_id: str, since: int = 0, db: Session = Depends(get_db)):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    balls = (
        db.query(Ball)
        .filter(Ball.match_id == match_id, Ball.sequence > since)
        .order_by(Ball.sequence.asc())
        .all()
    )
    return [
        {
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
        }
        for ball in balls
    ]


@app.post("/api/matches/{match_id}/predictions")
def submit_prediction(
    match_id: str,
    payload: PredictionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")

    try:
        prediction = reserve_prediction(
            db=db,
            match_id=match_id,
            user_id=user.id,
            bucket=payload.bucket,
        )
    except PredictionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return {
        "match_id": match_id,
        "inning_id": prediction.inning_id,
        "over_number": prediction.over_number,
        "bucket": prediction.bucket,
        "locked": prediction.locked,
    }


@app.get("/api/matches/{match_id}/leaderboard")
def get_leaderboard(match_id: str, db: Session = Depends(get_db)):
    scores = (
        db.query(PredictionScore, User)
        .join(User, User.id == PredictionScore.user_id)
        .filter(PredictionScore.match_id == match_id)
        .order_by(PredictionScore.points.desc(), User.name.asc())
        .all()
    )
    return [
        {
            "rank": rank,
            "user_id": user.id,
            "name": user.name,
            "points": score.points,
        }
        for rank, (score, user) in enumerate(scores, start=1)
    ]


@app.post("/api/matches/{match_id}/simulate")
async def simulate_match(
    match_id: str,
    admin: User = Depends(require_admin),
):
    payload = await generate_one_ball(match_id)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    return payload


@app.post("/api/matches/{match_id}/chat")
async def post_chat(
    match_id: str,
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")

    now = time.monotonic()
    key = (match_id, user.id)
    timestamps = chat_timestamps.setdefault(key, [])
    timestamps[:] = [sent_at for sent_at in timestamps if now - sent_at < 10]
    if len(timestamps) >= 5:
        raise HTTPException(
            status_code=429,
            detail="Maximum 5 messages allowed in 10 seconds",
        )

    if not await moderate_chat(payload.message):
        raise HTTPException(
            status_code=422,
            detail="Message was rejected as abusive",
        )

    chat_message = ChatMessage(
        match_id=match_id,
        user_id=user.id,
        message=payload.message,
    )
    db.add(chat_message)
    db.commit()
    db.refresh(chat_message)
    timestamps.append(now)

    chat_payload = {
        "id": chat_message.id,
        "match_id": match_id,
        "user_id": user.id,
        "name": user.name,
        "message": chat_message.message,
        "created_at": chat_message.created_at.isoformat(),
    }
    await manager.broadcast(match_id, {"type": "chat", "data": chat_payload})
    return chat_payload


@app.post("/api/matches/{match_id}/ask")
async def ask_match(
    match_id: str,
    payload: AskRequest,
    db: Session = Depends(get_db),
):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")

    inning = (
        db.query(Inning)
        .filter(Inning.match_id == match_id, Inning.is_current == True)
        .first()
    )
    if inning is None:
        return {"answer": "The information is unavailable in the stored match data."}

    question = payload.question.lower()
    overs = inning.legal_balls // 6
    ball_remainder = inning.legal_balls % 6
    overs_text = f"{overs}.{ball_remainder}"
    run_rate = round(
        inning.runs / (inning.legal_balls / 6),
        2,
    ) if inning.legal_balls else 0.0

    if "top scorer" in question or "highest scorer" in question:
        balls = db.query(Ball).filter(Ball.match_id == match_id, Ball.inning_id == inning.id).all()
        totals: dict[str, int] = {}
        for ball in balls:
            if ball.is_wide or ball.is_no_ball:
                continue
            totals[ball.batsman] = totals.get(ball.batsman, 0) + ball.runs
        if not totals:
            answer = "The top scorer is unavailable because no batting data is stored."
        else:
            batsman = max(totals, key=totals.get)
            answer = f"{batsman} is the top scorer with {totals[batsman]} runs."

    elif "wicket" in question:
        answer = f"{inning.wickets} wicket{'s' if inning.wickets != 1 else ''} have fallen."

    elif "run rate" in question or "current rate" in question:
        answer = f"The current run rate is {run_rate}."

    elif "over" in question or "overs" in question:
        answer = f"The innings has completed {overs_text} overs."

    elif "score" in question or "runs" in question:
        answer = f"The current score is {inning.runs}/{inning.wickets}."

    else:
        return {
            "answer": "That information is unavailable. I can answer score, wickets, overs, run rate, or top scorer questions."
        }

    answer = await generate_verified_answer(answer)

    return {"answer": answer}


@app.websocket("/ws")
async def websocket_match(
    websocket: WebSocket,
    matchId: str,
    since: int = 0,
):
    try:
        await websocket.accept()
        async with manager.lock:
            manager.connections.setdefault(matchId, set()).add(websocket)

            with SessionLocal() as db:
                missed_balls = (
                    db.query(Ball)
                    .filter(Ball.match_id == matchId, Ball.sequence > since)
                    .order_by(Ball.sequence.asc())
                    .all()
                )

            await websocket.send_json(
                {
                    "type": "replay_start",
                    "match_id": matchId,
                    "ball_count": len(missed_balls),
                }
            )

            for ball in missed_balls:
                await websocket.send_json(
                    {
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
                    }
                )

            await websocket.send_json(
                {
                    "type": "replay_end",
                    "match_id": matchId,
                    "ball_count": len(missed_balls),
                }
            )
    except (WebSocketDisconnect, RuntimeError):
        manager.disconnect(matchId, websocket)
        return

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(matchId, websocket)


@app.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == str(payload.email).lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        name=payload.name.strip(),
        email=str(payload.email).lower(),
        password_hash=hash_password(payload.password),
        role="fan",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return AuthResponse(
        access_token=create_access_token(user),
        user=AuthUser(
            id=user.id,
            name=user.name,
            email=user.email,
            role=user.role,
        ),
    )


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == str(payload.email).lower()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    return AuthResponse(
        access_token=create_access_token(user),
        user=AuthUser(
            id=user.id,
            name=user.name,
            email=user.email,
            role=user.role,
        ),
    )


@app.get("/api/auth/me")
def current_user(user: User = Depends(get_current_user)):
    return AuthUser(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
    )
