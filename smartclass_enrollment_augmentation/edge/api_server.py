from fastapi import FastAPI

app = FastAPI(title="Edge Bundle Server")


@app.get("/api/v1/status")
def status():
    return {"status": "healthy", "service": "edge-bundle-server"}


@app.get("/health")
def health():
    return {"status": "healthy"}
