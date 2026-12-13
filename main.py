from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from uuid import uuid4
import json

app = FastAPI(title="IncidentIQ")

class Payment(BaseModel):
    order_id: str
    amount_paise: int = Field(gt=0, strict=True)


class DemoPool:
    capacity = 2

    def __init__(self):
        self.in_use = 0

    def acquire(self):
        if self.in_use >= self.capacity:
            return False

        self.in_use += 1
        return True

    def release(self):
        self.in_use -= 1

pool = DemoPool()

def log(event, request_id):

    print(json.dumps({
        "time": datetime.now(timezone.utc).isoformat(),
        "service": "payments",
        "event": event,
        "request_id": request_id,
        "in_use": pool.in_use,
        "capacity": pool.capacity
    }), flush=True)


@app.get("/health")
async def health():
    return {"process": "running"}

@app.post("/payments")
async def pay(payment: Payment):

    request_id = uuid4().hex

    log("payment_started", request_id)

    if not pool.acquire():
        log("pool_exhausted", request_id)

        raise HTTPException(
            status_code=500,
            detail={
                "message": "Payment processing failed",
                "request_id": request_id
            }
        )

    try:
        log("slot_acquired", request_id)

        result = {
            "order_id": payment.order_id,
            "status": "simulated_success",
            "request_id": request_id
        }

        return result

    finally:
        pool.release()
        log("slot_released", request_id)