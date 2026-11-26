from pathlib import Path

from fastapi import BackgroundTasks, FastAPI
from fastapi.staticfiles import StaticFiles
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection

import data
from bot import run_bot

app = FastAPI()


@app.post("/api/offer")
async def offer(req: dict, bg: BackgroundTasks):
    conn = SmallWebRTCConnection(ice_servers=["stun:stun.l.google.com:19302"])
    await conn.initialize(sdp=req["sdp"], type=req["type"])
    bg.add_task(run_bot, conn)
    return conn.get_answer()


@app.get("/api/state")
def state():
    return data.state()


app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "frontend", html=True), name="ui")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="localhost", port=7860)
