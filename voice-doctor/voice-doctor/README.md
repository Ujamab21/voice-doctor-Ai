# Front Desk: Voice AI Doctor Appointment Assistant

Pipecat voice agent (check availability, book, cancel) plus a small web dashboard.

**LLM:** Google Gemini (`gemini-2.5-flash`, free quota). **STT/TTS:** ElevenLabs. **VAD:** Silero.

## Run
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # add GOOGLE_API_KEY and ELEVENLABS_API_KEY
python server.py
```
Open http://localhost:7860 and click **Try call** (allow the microphone).

## Pipeline
Browser mic (WebRTC) -> ElevenLabs STT -> Gemini with 3 registered tools -> ElevenLabs TTS -> browser speaker.
The caller is identified only by the phone number they speak; the agent reads it back and waits for a yes
before booking or cancelling. Data is mock and in-memory (`backend/data.py`), so it resets on restart.
The dashboard polls `/api/state` and highlights new bookings.
