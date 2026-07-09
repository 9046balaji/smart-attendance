from fastapi import FastAPI

app = FastAPI(title="Monitoring Dashboard")


@app.get("/health")
def health():
    return {"status": "healthy", "service": "monitoring-dashboard"}
