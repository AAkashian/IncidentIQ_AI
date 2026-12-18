"""Login endpoint for the React dashboard and API clients."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from security import authenticate, issue_token

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1024)


@router.post("/token")
async def login(body: LoginRequest):
    user = authenticate(body.username, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Username or password is incorrect.")
    return {"access_token": issue_token(user["username"], user["role"]), "token_type": "bearer", "user": user}
