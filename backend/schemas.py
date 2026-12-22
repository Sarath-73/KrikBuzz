from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class AuthUser(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUser


class MatchResponse(BaseModel):
    id: str
    name: str
    team_a: str
    team_b: str
    venue: str
    format: str
    status: str


class CurrentScoreResponse(BaseModel):
    runs: int
    wickets: int
    overs: str
    run_rate: float


class MatchListResponse(BaseModel):
    id: str
    name: str
    team_a: str
    team_b: str
    venue: str
    format: str
    status: str
    score: CurrentScoreResponse


class BallResponse(BaseModel):
    sequence: int
    over_number: int
    ball_number: int
    runs: int
    is_wicket: bool
    is_wide: bool
    is_no_ball: bool
    is_legal: bool
    batsman: str
    bowler: str
    commentary: str
    ai_commentary: str | None


class PredictionRequest(BaseModel):
    bucket: str = Field(pattern=r"^(0-5|6-10|11\+)$")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
