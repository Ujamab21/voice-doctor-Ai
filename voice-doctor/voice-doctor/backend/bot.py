"""Pipecat pipeline: mic -> ElevenLabs STT -> Gemini (tools) -> ElevenLabs TTS -> speaker."""
import os
from datetime import date

from dotenv import load_dotenv
from pipecat.adapters.schemas.function_schema import FunctionSchema
from pipecat.adapters.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frameworks.rtvi import RTVIObserver, RTVIProcessor
from pipecat.services.elevenlabs.stt import ElevenLabsSTTService
from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
from pipecat.services.google.llm import GoogleLLMService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport

import data

load_dotenv()

SYSTEM = f"""You are a friendly receptionist on a phone call for a clinic. Today is {date.today().isoformat()}.
You can check doctor availability, book an appointment, and cancel an appointment.
Rules:
- Keep replies short and natural; this is a voice call, so no lists, symbols or markdown.
- The caller is identified ONLY by the phone number they say. Ask for it before booking or cancelling.
- Read the number back digit by digit and wait for a clear yes before calling book_appointment or cancel_appointment.
- Offer at most 3 slots at a time. Use the exact slot_id from the tool result when booking.
- After a tool call, confirm the result in one sentence."""

tools = ToolsSchema(standard_tools=[
    FunctionSchema(
        name="check_doctor_availability",
        description="List free appointment slots. All filters optional.",
        properties={
            "doctor_name": {"type": "string", "description": "e.g. Asha Rao"},
            "speciality": {"type": "string", "description": "e.g. Cardiologist"},
            "date": {"type": "string", "description": "YYYY-MM-DD"},
        },
        required=[],
    ),
    FunctionSchema(
        name="book_appointment",
        description="Book a slot for the caller after they confirmed their phone number.",
        properties={
            "slot_id": {"type": "string"},
            "phone_number": {"type": "string", "description": "Caller's confirmed phone number"},
            "patient_name": {"type": "string"},
        },
        required=["slot_id", "phone_number"],
    ),
    FunctionSchema(
        name="cancel_appointment",
        description="Cancel the caller's appointment, found by their confirmed phone number.",
        properties={"phone_number": {"type": "string"}},
        required=["phone_number"],
    ),
])


async def run_bot(connection):
    transport = SmallWebRTCTransport(
        webrtc_connection=connection,
        params=TransportParams(audio_in_enabled=True, audio_out_enabled=True),
    )
    stt = ElevenLabsSTTService(api_key=os.getenv("ELEVENLABS_API_KEY"))
    tts = ElevenLabsTTSService(
        api_key=os.getenv("ELEVENLABS_API_KEY"),
        voice_id=os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM"),
    )
    llm = GoogleLLMService(api_key=os.getenv("GOOGLE_API_KEY"), model="gemini-2.5-flash")

    async def h_check(p: FunctionCallParams):
        await p.result_callback(data.check_availability(**p.arguments))

    async def h_book(p: FunctionCallParams):
        await p.result_callback(data.book(**p.arguments))

    async def h_cancel(p: FunctionCallParams):
        await p.result_callback(data.cancel(**p.arguments))

    llm.register_function("check_doctor_availability", h_check)
    llm.register_function("book_appointment", h_book)
    llm.register_function("cancel_appointment", h_cancel)

    context = LLMContext([{"role": "system", "content": SYSTEM}], tools)
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer())
    )
    rtvi = RTVIProcessor()  # sends transcripts / speaking events to the browser

    pipeline = Pipeline([
        transport.input(), rtvi, stt, user_agg, llm, tts,
        transport.output(), assistant_agg,
    ])
    task = PipelineTask(
        pipeline,
        params=PipelineParams(enable_metrics=False),
        observers=[RTVIObserver(rtvi)],
    )

    @transport.event_handler("on_client_connected")
    async def _on_connected(_t, _c):
        context.add_message({"role": "user", "content": "Greet the caller briefly and ask how you can help."})
        await task.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def _on_disconnected(_t, _c):
        await task.cancel()

    await PipelineRunner(handle_sigint=False).run(task)
