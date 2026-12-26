from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="EvalGate Engine", docs_url=None, redoc_url=None, openapi_url=None)


class Health(BaseModel):
    status: Literal["UP"] = "UP"


@app.get("/health")
async def health() -> Health:
    return Health()
