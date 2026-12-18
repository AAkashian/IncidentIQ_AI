"""LiteLLM assistant API and framework-independent tool catalog."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from investigation_tools import openai_tool_definitions
from llm_assistant import run_assistant


router = APIRouter(prefix="/ai", tags=["AI investigation assistant"])


class AssistantQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    model: str | None = Field(
        default=None,
        max_length=120,
        pattern=r"^(gemini|groq)/[A-Za-z0-9._:-]{1,100}$",
        description="Optional Gemini or Groq LiteLLM model identifier.",
    )


class SpecialistQuestion(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=120)


@router.get("/tools")
async def list_investigation_tools():
    return {"tools": openai_tool_definitions(), "access": "read-only"}


@router.post("/chat")
async def ask_assistant(body: AssistantQuestion):
    result = await run_assistant(body.question, model=body.model)
    if not result.get("ok"):
        raise HTTPException(status_code=503, detail=result)
    return result


@router.get("/specialists")
async def list_adk_specialists():
    return {
        "specialists": ["logs", "database", "github", "monitoring"],
        "framework": "Google ADK",
        "transport": "MCP over stdio",
    }


@router.post("/specialists/{specialist}")
async def ask_adk_specialist(specialist: str, body: SpecialistQuestion):
    try:
        from adk_agents import run_specialist

        return await run_specialist(specialist, body.prompt, session_id=body.session_id)
    except (ImportError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"ADK specialist execution failed ({type(error).__name__}).") from error
