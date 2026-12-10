import os
import socket

from fastapi import FastAPI, HTTPException
from prometheus_fastapi_instrumentator import Instrumentator, metrics
from pydantic import BaseModel

app = FastAPI(title="TP2-DEV")

# --------------------------------------------------------------------------
# Observability: expose Prometheus metrics on /metrics
# (http_requests_total, http_request_duration_seconds, ...)
# --------------------------------------------------------------------------
instrumentator = Instrumentator(excluded_handlers=["/metrics", "/health"])
instrumentator.add(metrics.requests())
instrumentator.add(
    metrics.latency(buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5))
)
instrumentator.instrument(app).expose(app, include_in_schema=False)


@app.get("/")
def read_root():
    return {"message": "it works !"}


@app.get("/health")
def health():
    """Used by Kubernetes liveness / readiness probes."""
    return {"status": "ok"}


@app.get("/version")
def version():
    """Version baked into the image (used to demo rolling updates)."""
    return {"version": os.getenv("APP_VERSION", "dev"), "hostname": socket.gethostname()}


def get_ip() -> str:
    """IP of the network interface that is connected to the Internet."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


@app.get("/greeting")
def greeting(name: str):
    return {
        "message": f"Hello, {name}",
        "developer": "Dev2",
        "hostname": socket.gethostname(),
        "IP": get_ip(),
    }


class DivideInput(BaseModel):
    a: float
    b: float


class ItemUpdate(BaseModel):
    name: str


@app.post("/divide")
def divide(data: DivideInput):
    if data.b == 0:
        raise HTTPException(
            status_code=400,
            detail="Division by zero is not allowed"
        )

    return {
        "result a/b=": data.a / data.b,
        "developer": "Dev2"
    }


@app.get("/addition")
def addition(a: float, b: float):
    result = a + b
    if result.is_integer():
        result = int(result)
    return {"result a+b=": result, "developer": "Dev1"}


@app.post("/multiply")
def multiply(a: float, b: float):
    result = a * b
    if result.is_integer():
        result = int(result)
    return {"result a*b=": result, "developer": "Dev1"}


items = {1: {"name": "Item 1"}, 2: {"name": "Item 2"}, 3: {"name": "Item 3"}}


def delete_by_id(collection: dict, id: int):
    """Supprime un élément par id dans n'importe quel dict, ou lève une 404."""
    if id not in collection:
        raise HTTPException(status_code=404, detail=f"Item {id} not found")
    return collection.pop(id)


@app.delete("/remove/{id}")
def remove(id: int):
    removed = delete_by_id(items, id)
    return {"removed": removed, "id": id, "developer": "Dev1"}


@app.put("/update/{id}")
def update_item(id: int, data: ItemUpdate):
    if id not in items:
        raise HTTPException(status_code=404, detail="Item not found")
    items[id]["name"] = data.name
    return {"message": f"Item {id} updated", "item": items[id], "developer": "Dev2"}


# --------------------------------------------------------------------------
# Demo endpoints used ONLY for the Kubernetes / Grafana demonstrations
# --------------------------------------------------------------------------
@app.get("/error")
def simulate_error():
    """Always returns HTTP 500 -> used to trigger the 'high 5xx rate' alert."""
    raise HTTPException(status_code=500, detail="Simulated server error")


@app.get("/cpu")
def burn_cpu(n: int = 200000):
    """CPU-bound endpoint -> used to trigger the HorizontalPodAutoscaler."""
    n = min(max(n, 1), 5_000_000)
    total = 0
    for i in range(n):
        total += (i * i) % 7
    return {"iterations": n, "checksum": total, "hostname": socket.gethostname()}
