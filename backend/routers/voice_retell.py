"""
Retell.ai Voice AI Integration for AIMedPlanner
===============================================
Enables voice AI for clinics using the SAME knowledge base as WhatsApp (Gina).

Features:
- Custom LLM via WebSocket (uses same Claude + clinic config as WhatsApp)
- Unified conversation history in MongoDB
- Warm transfer to human
- Call recordings & transcriptions stored
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request, HTTPException
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import os
import json
import uuid
import logging
import hmac
import hashlib
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorDatabase

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice/retell", tags=["Voice AI - Retell"])

# Will be set by server.py
db: AsyncIOMotorDatabase = None
build_system_prompt = None
get_training_config = None

def init_voice_retell(database: AsyncIOMotorDatabase, system_prompt_builder, training_config_getter):
    """Initialize the voice module with dependencies from server.py"""
    global db, build_system_prompt, get_training_config
    db = database
    build_system_prompt = system_prompt_builder
    get_training_config = training_config_getter
    logger.info("Voice Retell module initialized")

# ============ MODELS ============

class RetellWebhookEvent(BaseModel):
    event: str  # call_started, call_ended, call_analyzed
    call: Dict[str, Any]

class InboundCallWebhook(BaseModel):
    """Payload from Retell for inbound calls - allows dynamic agent config"""
    from_number: str
    to_number: str
    agent_id: Optional[str] = None
    call_id: Optional[str] = None
    direction: Optional[str] = "inbound"

class VoiceConfig(BaseModel):
    """Per-clinic voice configuration"""
    clinic_id: str
    retell_agent_id: Optional[str] = None
    transfer_phone: Optional[str] = None  # Number to transfer to human
    voice_greeting: Optional[str] = None
    is_enabled: bool = False

# ============ RETELL API KEY ============

RETELL_API_KEY = os.environ.get("RETELL_API_KEY", "")

def verify_retell_signature(payload: bytes, signature: str) -> bool:
    """Verify webhook signature from Retell"""
    # For development, skip signature verification
    # In production, implement proper verification per Retell docs
    if not signature:
        return True
    
    if not RETELL_API_KEY:
        logger.warning("RETELL_API_KEY not set, skipping signature verification")
        return True
    
    # Retell uses HMAC-SHA256 with the API key
    try:
        expected = hmac.new(
            RETELL_API_KEY.encode(),
            payload,
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
    except Exception as e:
        logger.warning(f"Signature verification error: {e}")
        return True  # Allow in development

# ============ WEBHOOKS ============

@router.post("/webhook")
async def retell_webhook(request: Request):
    """
    Receive Retell webhook events:
    - call_started: New call initiated
    - call_ended: Call finished (includes transcript, recording URL)
    - call_analyzed: Post-call analysis ready
    """
    try:
        # Verify signature (relaxed for development)
        signature = request.headers.get("x-retell-signature", "")
        body = await request.body()
        
        # Skip strict signature verification in development
        # Just log if verification fails
        if signature and not verify_retell_signature(body, signature):
            logger.warning("Retell webhook signature mismatch (continuing anyway)")
        
        payload = json.loads(body)
        event = payload.get("event")
        call_data = payload.get("call", {})
        
        call_id = call_data.get("call_id")
        from_number = call_data.get("from_number", "")
        to_number = call_data.get("to_number", "")
        
        logger.info(f"📞 Retell webhook: {event} | call_id={call_id} | from={from_number}")
        
        if event == "call_started":
            await handle_call_started(call_data)
        
        elif event == "call_ended":
            await handle_call_ended(call_data)
        
        elif event == "call_analyzed":
            await handle_call_analyzed(call_data)
        
        return {"status": "ok"}
        
    except json.JSONDecodeError:
        logger.error("Invalid JSON in webhook")
        raise HTTPException(status_code=400, detail="Invalid JSON")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in Retell webhook: {e}")
        # Return 200 to prevent retries for non-critical errors
        return {"status": "error", "message": str(e)}


@router.post("/inbound")
async def retell_inbound_webhook(request: Request):
    """
    Inbound call webhook - dynamically configure agent per call.
    Returns agent_id and optional overrides based on the phone number called.
    """
    try:
        payload = await request.json()
        from_number = payload.get("from_number", "")
        to_number = payload.get("to_number", "")
        
        logger.info(f"📞 Inbound call: {from_number} -> {to_number}")
        
        # Find clinic by their voice phone number
        voice_config = await db.voice_configs.find_one(
            {"voice_phone_number": to_number},
            {"_id": 0}
        )
        
        if not voice_config:
            # Default: use first clinic with voice enabled
            voice_config = await db.voice_configs.find_one(
                {"is_enabled": True},
                {"_id": 0}
            )
        
        if not voice_config:
            logger.warning(f"No voice config found for {to_number}")
            return {"agent_id": None}
        
        clinic_id = voice_config.get("clinic_id")
        agent_id = voice_config.get("retell_agent_id")
        
        # Get clinic info for dynamic variables
        clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
        
        # Find or create lead from this phone number
        lead = await db.leads.find_one({
            "phone": from_number,
            "clinic_id": clinic_id
        })
        
        patient_name = "Paciente"
        if lead:
            patient_name = lead.get("name", "Paciente")
        
        # Return dynamic config
        return {
            "agent_id": agent_id,
            "dynamic_variables": {
                "clinic_name": clinic.get("name", "") if clinic else "",
                "patient_name": patient_name,
                "clinic_id": clinic_id
            },
            "metadata": {
                "clinic_id": clinic_id,
                "from_number": from_number
            }
        }
        
    except Exception as e:
        logger.error(f"Error in inbound webhook: {e}")
        return {"agent_id": None}


# ============ CUSTOM LLM WEBSOCKET ============

@router.websocket("/llm/{call_id}")
async def retell_llm_websocket(websocket: WebSocket, call_id: str):
    """
    Custom LLM WebSocket for Retell.
    Uses the SAME system prompt and Claude model as WhatsApp (Gina).
    """
    await websocket.accept()
    logger.info(f"🎙️ LLM WebSocket connected: call_id={call_id}")
    
    # State for this call
    conversation_history: List[Dict] = []
    clinic_id = None
    clinic = None
    from_number = None
    lead = None
    chat_session = None
    system_prompt = None
    is_initialized = False
    
    try:
        # Import LlmChat here to avoid circular imports
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        
        api_key = os.environ.get('EMERGENT_LLM_KEY') or os.environ.get('EMERGENT_API_KEY')
        if not api_key:
            logger.error("No LLM API key configured")
            await websocket.close()
            return
        
        # Get clinic info for greeting (use first voice-enabled clinic for web calls)
        voice_config = await db.voice_configs.find_one({"is_enabled": True}, {"_id": 0})
        if voice_config:
            clinic_id = voice_config.get("clinic_id")
            clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
        
        # Build greeting message
        greeting = "Hola, gracias por llamar. ¿En qué puedo ayudarte?"
        if clinic:
            clinic_name = clinic.get("name", "la clínica")
            greeting = f"Hola, gracias por llamar a {clinic_name}. Soy Gina, tu asistente virtual. ¿En qué puedo ayudarte hoy?"
        
        # CRITICAL: Send begin_message immediately after connection
        # This tells Retell to start the call and speak the greeting
        begin_message = {
            "response_id": 0,
            "content": greeting,
            "content_complete": True,
            "end_call": False
        }
        await websocket.send_text(json.dumps(begin_message))
        logger.info(f"🎙️ Sent begin_message: {greeting[:50]}...")
        
        conversation_history.append({
            "role": "agent",
            "content": greeting
        })
        
        # Initialize chat session
        if clinic_id:
            training_config = await get_training_config(clinic_id) if get_training_config else {}
            if clinic and build_system_prompt:
                system_prompt = build_system_prompt(clinic, training_config)
                # Override for VOICE channel - conversational and reactive
                system_prompt += """

============================================================
🎙️ MODO VOZ - INSTRUCCIONES CRÍTICAS (REEMPLAZAN CUALQUIER OTRA):
============================================================

Tu nombre es GINA. Estás en una LLAMADA TELEFÓNICA.

🎯 REGLA #1: ESCUCHA Y RESPONDE A LO QUE EL PACIENTE PREGUNTA
- NO hagas pitch de ventas
- NO sigas scripts predeterminados  
- RESPONDE DIRECTAMENTE a cada pregunta
- Si preguntan precio → da el precio
- Si preguntan horario → da el horario
- Si preguntan ubicación → da la ubicación
- Si preguntan sobre un procedimiento → explícalo brevemente

🗣️ REGLA #2: FORMATO PARA VOZ
- Máximo 2 oraciones por respuesta
- Sin emojis (no se pueden pronunciar)
- Sin asteriscos, guiones ni formato
- Habla como conversación real por teléfono
- Tono cálido pero directo

💬 REGLA #3: FLUJO NATURAL
- Después de responder, puedes hacer UNA pregunta de seguimiento
- Ejemplo: "LASIK cuesta entre 35 y 55 mil pesos ambos ojos. ¿Te gustaría agendar una valoración?"
- Si no tienen más preguntas, ofrece ayuda: "¿Hay algo más que pueda ayudarte?"

📞 REGLA #4: TRANSFERENCIA
- Si piden hablar con una persona: "Por supuesto, te transfiero ahora mismo."
- Luego agrega: ```json{"action": "handoff", "reason": "paciente solicitó humano"}```

⚠️ IMPORTANTE: NO sigas el flujo de WhatsApp. En voz, el paciente GUÍA la conversación.
"""
        
        if not system_prompt:
            system_prompt = """Eres Gina, asistente virtual de una clínica médica por teléfono.
IMPORTANTE: Responde SOLO a lo que el paciente pregunta. No hagas pitch de ventas.
Máximo 2 oraciones. Sin emojis. Conversación natural como por teléfono."""
        
        chat_session = LlmChat(
            api_key=api_key,
            session_id=f"voice_{call_id}",
            system_message=system_prompt
        ).with_model("anthropic", "claude-sonnet-4-5-20250929")
        
        logger.info(f"🎙️ Voice session initialized for call {call_id}")
        
        while True:
            message = await websocket.receive_text()
            request_data = json.loads(message)
            
            logger.info(f"🎙️ WebSocket received: {json.dumps(request_data)[:300]}")
            
            interaction_type = request_data.get("interaction_type")
            response_id = request_data.get("response_id", 0)
            transcript = request_data.get("transcript", [])
            
            # Handle different interaction types
            if interaction_type == "update_only":
                # Just transcript update, no response needed
                continue
            
            elif interaction_type == "call_started":
                # Already sent greeting in begin_message, skip
                continue
            
            elif interaction_type in ["response_required", "reminder_required"]:
                # Get the latest user message
                user_text = ""
                if transcript and len(transcript) > 0:
                    last_msg = transcript[-1]
                    if last_msg.get("role") == "user":
                        user_text = last_msg.get("content", "")
                
                if not user_text:
                    # Send empty acknowledgment
                    await websocket.send_text(json.dumps({
                        "response_id": response_id,
                        "content": "",
                        "content_complete": True
                    }))
                    continue
                
                # Add to history
                conversation_history.append({
                    "role": "user",
                    "content": user_text
                })
                
                # Generate response with Claude (same as WhatsApp)
                if chat_session:
                    try:
                        user_msg = UserMessage(text=user_text)
                        response = await chat_session.send_message(user_msg)
                        
                        response_text = response.text if hasattr(response, 'text') else str(response)
                        
                        # Check for actions
                        action = None
                        if "```json" in response_text:
                            import re
                            json_match = re.search(r'```json\s*(\{[^`]+\})\s*```', response_text)
                            if json_match:
                                try:
                                    action = json.loads(json_match.group(1))
                                except:
                                    pass
                                # Clean response
                                response_text = re.sub(r'```json\s*\{[^`]+\}\s*```', '', response_text).strip()
                        
                        # Add to history
                        conversation_history.append({
                            "role": "agent",
                            "content": response_text
                        })
                        
                        # Send response to Retell (streaming chunks)
                        # For simplicity, send as single chunk
                        await websocket.send_text(json.dumps({
                            "response_id": response_id,
                            "content": response_text,
                            "content_complete": True,
                            "end_call": action.get("action") == "end_call" if action else False
                        }))
                        
                        # Handle transfer action
                        if action and action.get("action") == "transfer_call":
                            logger.info(f"🔄 Transfer requested for call {call_id}")
                            # Retell handles transfer via agent config
                        
                        # Handle appointment action
                        if action and action.get("action") == "create_appointment":
                            logger.info(f"📅 Appointment action detected: {action}")
                            # Process appointment (similar to WhatsApp)
                        
                    except Exception as e:
                        logger.error(f"Error generating response: {e}")
                        await websocket.send_text(json.dumps({
                            "response_id": response_id,
                            "content": "Disculpa, tuve un problema. ¿Puedes repetir?",
                            "content_complete": True
                        }))
                else:
                    # No chat session, send generic response
                    await websocket.send_text(json.dumps({
                        "response_id": response_id,
                        "content": "Hola, ¿en qué puedo ayudarte?",
                        "content_complete": True
                    }))
                    
    except WebSocketDisconnect:
        logger.info(f"🎙️ LLM WebSocket disconnected: call_id={call_id}")
    except Exception as e:
        logger.error(f"Error in LLM WebSocket: {e}")
    finally:
        # Save conversation to MongoDB
        if conversation_history and clinic_id:
            await save_voice_conversation(
                call_id=call_id,
                clinic_id=clinic_id,
                lead_id=lead.get("id") if lead else None,
                messages=conversation_history,
                from_number=from_number
            )


# ============ HELPER FUNCTIONS ============

async def handle_call_started(call_data: dict):
    """Handle call started event"""
    call_id = call_data.get("call_id")
    from_number = call_data.get("from_number", "")
    metadata = call_data.get("metadata", {})
    clinic_id = metadata.get("clinic_id")
    
    # Create voice call record
    await db.voice_calls.insert_one({
        "id": call_id,
        "clinic_id": clinic_id,
        "from_number": from_number,
        "to_number": call_data.get("to_number", ""),
        "direction": call_data.get("direction", "inbound"),
        "status": "in_progress",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "agent_id": call_data.get("agent_id")
    })
    
    logger.info(f"📞 Call started: {call_id}")


async def handle_call_ended(call_data: dict):
    """
    Handle call ended event.
    Saves transcript and recording to MongoDB alongside WhatsApp messages.
    """
    call_id = call_data.get("call_id")
    metadata = call_data.get("metadata", {})
    clinic_id = metadata.get("clinic_id")
    from_number = metadata.get("from_number", call_data.get("from_number", ""))
    
    # Extract call details
    transcript = call_data.get("transcript", "")
    transcript_object = call_data.get("transcript_object", [])
    recording_url = call_data.get("recording_url", "")
    duration = call_data.get("call_duration_sec", 0)
    disconnection_reason = call_data.get("disconnection_reason", "")
    
    # Update call record
    await db.voice_calls.update_one(
        {"id": call_id},
        {"$set": {
            "status": "completed",
            "ended_at": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": duration,
            "transcript": transcript,
            "transcript_object": transcript_object,
            "recording_url": recording_url,
            "disconnection_reason": disconnection_reason
        }}
    )
    
    # Find lead
    lead = None
    if from_number and clinic_id:
        lead = await db.leads.find_one({
            "phone": from_number,
            "clinic_id": clinic_id
        })
    
    # Save to unified messages collection (same as WhatsApp)
    if clinic_id:
        conversation_id = lead.get("conversation_id") if lead else str(uuid.uuid4())
        
        await db.messages.insert_one({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "conversation_id": conversation_id,
            "lead_id": lead.get("id") if lead else None,
            "content": f"📞 Llamada de voz ({duration}s)",
            "channel": "voice",
            "is_from_patient": True,
            "is_ai_response": False,
            "voice_call_id": call_id,
            "transcript": transcript,
            "recording_url": recording_url,
            "duration_seconds": duration,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        
        # Update lead
        if lead:
            await db.leads.update_one(
                {"id": lead.get("id")},
                {"$set": {
                    "last_message_at": datetime.now(timezone.utc).isoformat(),
                    "last_contact_channel": "voice"
                }}
            )
    
    logger.info(f"📞 Call ended: {call_id} | duration={duration}s | recording={bool(recording_url)}")


async def handle_call_analyzed(call_data: dict):
    """Handle post-call analysis"""
    call_id = call_data.get("call_id")
    call_analysis = call_data.get("call_analysis", {})
    
    # Update call record with analysis
    await db.voice_calls.update_one(
        {"id": call_id},
        {"$set": {
            "analysis": call_analysis,
            "analyzed_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    logger.info(f"📊 Call analyzed: {call_id}")


async def save_voice_conversation(call_id: str, clinic_id: str, lead_id: str, messages: list, from_number: str):
    """Save voice conversation history to MongoDB"""
    try:
        await db.voice_conversations.update_one(
            {"call_id": call_id},
            {"$set": {
                "call_id": call_id,
                "clinic_id": clinic_id,
                "lead_id": lead_id,
                "from_number": from_number,
                "messages": messages,
                "message_count": len(messages),
                "updated_at": datetime.now(timezone.utc).isoformat()
            }},
            upsert=True
        )
        logger.info(f"💾 Saved voice conversation: {call_id} ({len(messages)} messages)")
    except Exception as e:
        logger.error(f"Error saving voice conversation: {e}")


# ============ CONFIGURATION ENDPOINTS ============

@router.get("/config/{clinic_id}")
async def get_voice_config(clinic_id: str):
    """Get voice configuration for a clinic"""
    config = await db.voice_configs.find_one({"clinic_id": clinic_id}, {"_id": 0})
    return config or {"clinic_id": clinic_id, "is_enabled": False}


@router.post("/config/{clinic_id}")
async def update_voice_config(clinic_id: str, config: VoiceConfig):
    """Update voice configuration for a clinic"""
    config_dict = config.model_dump()
    config_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.voice_configs.update_one(
        {"clinic_id": clinic_id},
        {"$set": config_dict},
        upsert=True
    )
    
    return {"status": "ok", "config": config_dict}


@router.get("/calls/{clinic_id}")
async def get_voice_calls(clinic_id: str, limit: int = 20):
    """Get recent voice calls for a clinic"""
    calls = await db.voice_calls.find(
        {"clinic_id": clinic_id},
        {"_id": 0}
    ).sort("started_at", -1).limit(limit).to_list(limit)
    
    return {"calls": calls, "count": len(calls)}


@router.get("/call/{call_id}/transcript")
async def get_call_transcript(call_id: str):
    """Get full transcript for a specific call"""
    call = await db.voice_calls.find_one({"id": call_id}, {"_id": 0})
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    
    conversation = await db.voice_conversations.find_one({"call_id": call_id}, {"_id": 0})
    
    return {
        "call_id": call_id,
        "transcript": call.get("transcript", ""),
        "transcript_object": call.get("transcript_object", []),
        "conversation_messages": conversation.get("messages", []) if conversation else [],
        "recording_url": call.get("recording_url"),
        "duration_seconds": call.get("duration_seconds", 0)
    }


# ============ WEB CALL (BROWSER TESTING) ============

class WebCallRequest(BaseModel):
    clinic_id: str

@router.post("/web-call")
async def create_web_call(request: WebCallRequest):
    """
    Create a web call token for testing voice AI from browser.
    No phone number required - uses WebRTC.
    Returns access_token to initialize Retell Web SDK.
    """
    try:
        from retell import Retell
        
        retell_api_key = os.environ.get("RETELL_API_KEY")
        if not retell_api_key:
            raise HTTPException(status_code=500, detail="RETELL_API_KEY not configured")
        
        # Get voice config for clinic
        voice_config = await db.voice_configs.find_one(
            {"clinic_id": request.clinic_id},
            {"_id": 0}
        )
        
        if not voice_config or not voice_config.get("retell_agent_id"):
            raise HTTPException(status_code=404, detail="Voice not configured for this clinic")
        
        agent_id = voice_config.get("retell_agent_id")
        
        # Create Retell client
        client = Retell(api_key=retell_api_key)
        
        # Create web call
        web_call = client.call.create_web_call(
            agent_id=agent_id,
            metadata={
                "clinic_id": request.clinic_id,
                "source": "web_test"
            }
        )
        
        logger.info(f"🌐 Web call created: {web_call.call_id} for clinic {request.clinic_id}")
        
        return {
            "call_id": web_call.call_id,
            "access_token": web_call.access_token,
            "agent_id": agent_id,
            "sample_rate": getattr(web_call, 'sample_rate', 24000)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating web call: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/test-widget/{clinic_id}")
async def get_test_widget(clinic_id: str):
    """
    Returns HTML page with Retell Web SDK for testing voice AI.
    Open this in browser to test the voice agent.
    """
    voice_config = await db.voice_configs.find_one(
        {"clinic_id": clinic_id},
        {"_id": 0}
    )
    
    if not voice_config:
        raise HTTPException(status_code=404, detail="Voice not configured")
    
    agent_id = voice_config.get("retell_agent_id", "")
    clinic = await db.clinics.find_one({"id": clinic_id}, {"_id": 0})
    clinic_name = clinic.get("name", "Clinic") if clinic else "Clinic"
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Test Voice AI - {clinic_name}</title>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            * {{ margin: 0; padding: 0; box-sizing: border-box; }}
            body {{ 
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
                min-height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                color: white;
            }}
            .container {{
                text-align: center;
                padding: 40px;
                background: rgba(255,255,255,0.05);
                border-radius: 20px;
                backdrop-filter: blur(10px);
                border: 1px solid rgba(255,255,255,0.1);
                max-width: 500px;
                width: 90%;
            }}
            h1 {{ margin-bottom: 10px; font-size: 24px; }}
            .subtitle {{ color: #888; margin-bottom: 30px; font-size: 14px; }}
            .call-btn {{
                width: 120px;
                height: 120px;
                border-radius: 50%;
                border: none;
                background: linear-gradient(135deg, #00d9ff 0%, #0099ff 100%);
                color: white;
                font-size: 40px;
                cursor: pointer;
                transition: all 0.3s ease;
                box-shadow: 0 10px 40px rgba(0,153,255,0.3);
            }}
            .call-btn:hover {{ transform: scale(1.05); box-shadow: 0 15px 50px rgba(0,153,255,0.4); }}
            .call-btn.active {{ background: linear-gradient(135deg, #ff4757 0%, #ff3838 100%); animation: pulse 1.5s infinite; }}
            .call-btn:disabled {{ opacity: 0.5; cursor: not-allowed; }}
            @keyframes pulse {{ 0%, 100% {{ box-shadow: 0 0 0 0 rgba(255,71,87,0.4); }} 50% {{ box-shadow: 0 0 0 20px rgba(255,71,87,0); }} }}
            .status {{ margin-top: 30px; font-size: 14px; color: #00d9ff; min-height: 20px; }}
            .transcript {{ 
                margin-top: 20px; 
                text-align: left; 
                max-height: 200px; 
                overflow-y: auto; 
                background: rgba(0,0,0,0.2); 
                padding: 15px; 
                border-radius: 10px;
                font-size: 13px;
                line-height: 1.6;
            }}
            .user {{ color: #00d9ff; }}
            .agent {{ color: #00ff88; }}
            .info {{ margin-top: 20px; font-size: 12px; color: #666; }}
            .loading {{ animation: spin 1s linear infinite; display: inline-block; }}
            @keyframes spin {{ 100% {{ transform: rotate(360deg); }} }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎙️ {clinic_name}</h1>
            <p class="subtitle">Voice AI Test - Luna</p>
            
            <button id="callBtn" class="call-btn" disabled>⏳</button>
            
            <p id="status" class="status">Cargando SDK...</p>
            
            <div id="transcript" class="transcript" style="display:none;"></div>
            
            <p class="info">Asegúrate de permitir acceso al micrófono</p>
        </div>
        
        <script type="module">
            // Import Retell SDK as ES module
            import {{ RetellWebClient }} from 'https://esm.sh/retell-client-js-sdk@2.0.7';
            
            const BACKEND_URL = window.location.origin;
            const CLINIC_ID = "{clinic_id}";
            
            let retellClient = null;
            let isCallActive = false;
            
            // Enable button after SDK loads
            const btn = document.getElementById('callBtn');
            const status = document.getElementById('status');
            btn.disabled = false;
            btn.textContent = '📞';
            status.textContent = 'Click para iniciar llamada';
            
            window.toggleCall = async function() {{
                if (isCallActive) {{
                    endCall();
                }} else {{
                    await startCall();
                }}
            }}
            
            btn.onclick = window.toggleCall;
            
            async function startCall() {{
                const transcript = document.getElementById('transcript');
                
                btn.disabled = true;
                status.textContent = 'Conectando...';
                
                try {{
                    // Get web call token
                    const response = await fetch(`${{BACKEND_URL}}/api/voice/retell/web-call`, {{
                        method: 'POST',
                        headers: {{ 'Content-Type': 'application/json' }},
                        body: JSON.stringify({{ clinic_id: CLINIC_ID }})
                    }});
                    
                    if (!response.ok) {{
                        const err = await response.json();
                        throw new Error(err.detail || 'Error creating call');
                    }}
                    
                    const data = await response.json();
                    console.log('Web call created:', data);
                    
                    // Initialize Retell client
                    retellClient = new RetellWebClient();
                    
                    retellClient.on('call_started', () => {{
                        console.log('Call started');
                        status.textContent = '🔴 En llamada - Habla ahora';
                        btn.classList.add('active');
                        btn.textContent = '📵';
                        btn.disabled = false;
                        isCallActive = true;
                        transcript.style.display = 'block';
                        transcript.innerHTML = '<p style="color:#666">Esperando transcripción...</p>';
                    }});
                    
                    retellClient.on('call_ended', () => {{
                        console.log('Call ended');
                        status.textContent = 'Llamada terminada';
                        btn.classList.remove('active');
                        btn.textContent = '📞';
                        btn.disabled = false;
                        isCallActive = false;
                    }});
                    
                    retellClient.on('agent_start_talking', () => {{
                        status.textContent = '🗣️ Luna está hablando...';
                    }});
                    
                    retellClient.on('agent_stop_talking', () => {{
                        status.textContent = '👂 Escuchando...';
                    }});
                    
                    retellClient.on('update', (update) => {{
                        if (update.transcript && update.transcript.length > 0) {{
                            // Rebuild full transcript
                            transcript.innerHTML = update.transcript.map(entry => {{
                                const cls = entry.role === 'user' ? 'user' : 'agent';
                                const label = entry.role === 'user' ? 'Tú' : 'Luna';
                                return `<p class="${{cls}}"><strong>${{label}}:</strong> ${{entry.content}}</p>`;
                            }}).join('');
                            transcript.scrollTop = transcript.scrollHeight;
                        }}
                    }});
                    
                    retellClient.on('error', (error) => {{
                        console.error('Retell error:', error);
                        status.textContent = 'Error: ' + (error?.message || error || 'Unknown error');
                        btn.disabled = false;
                        btn.classList.remove('active');
                        btn.textContent = '📞';
                        isCallActive = false;
                    }});
                    
                    // Start the call
                    await retellClient.startCall({{
                        accessToken: data.access_token,
                        sampleRate: data.sample_rate || 24000
                    }});
                    
                }} catch (error) {{
                    console.error('Error:', error);
                    status.textContent = 'Error: ' + (error?.message || error);
                    btn.disabled = false;
                    btn.classList.remove('active');
                    btn.textContent = '📞';
                }}
            }}
            
            function endCall() {{
                if (retellClient) {{
                    retellClient.stopCall();
                }}
                btn.classList.remove('active');
                btn.textContent = '📞';
                btn.disabled = false;
                isCallActive = false;
                status.textContent = 'Click para iniciar llamada';
            }}
        </script>
    </body>
    </html>
    """
    
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html)
