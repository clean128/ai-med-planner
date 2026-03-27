"""
Compatibility layer for emergentintegrations SDK.
Provides drop-in replacements using native APIs (Anthropic, OpenAI, Stripe).
"""
import os
import httpx
from typing import Optional, Any, Dict
from dataclasses import dataclass


# ============ LLM CHAT ============

@dataclass
class ChatResponse:
    """Response from LLM chat"""
    text: str
    raw: Optional[Dict] = None


@dataclass
class UserMessage:
    """User message for chat"""
    text: str


class LlmChat:
    """
    Drop-in replacement for emergentintegrations.llm.chat.LlmChat
    Uses Anthropic Claude API directly.
    """
    
    def __init__(self, api_key: str, session_id: str = "", system_message: str = ""):
        self.api_key = api_key
        self.session_id = session_id
        self.system_message = system_message
        self.model = "claude-sonnet-4-5-20250929"
        self.provider = "anthropic"
        self.messages = []
    
    def with_model(self, provider: str, model: str) -> "LlmChat":
        """Set the model to use"""
        self.provider = provider
        self.model = model
        return self
    
    async def send_message(self, message: UserMessage) -> ChatResponse:
        """Send a message and get response"""
        self.messages.append({"role": "user", "content": message.text})
        
        if self.provider == "anthropic":
            return await self._call_anthropic(message.text)
        else:
            # Fallback to OpenAI-compatible
            return await self._call_openai(message.text)
    
    async def _call_anthropic(self, user_text: str) -> ChatResponse:
        """Call Anthropic Claude API"""
        # Use ANTHROPIC_API_KEY if available, fallback to EMERGENT_LLM_KEY, then passed api_key
        api_key = os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('EMERGENT_LLM_KEY') or self.api_key
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json"
                },
                json={
                    "model": self.model,
                    "max_tokens": 4096,
                    "system": self.system_message,
                    "messages": self.messages
                }
            )
            response.raise_for_status()
            data = response.json()
            
            # Extract text from response
            text = ""
            for block in data.get("content", []):
                if block.get("type") == "text":
                    text += block.get("text", "")
            
            # Add assistant response to history
            self.messages.append({"role": "assistant", "content": text})
            
            return ChatResponse(text=text, raw=data)
    
    async def _call_openai(self, user_text: str) -> ChatResponse:
        """Call OpenAI-compatible API"""
        messages = []
        if self.system_message:
            messages.append({"role": "system", "content": self.system_message})
        messages.extend(self.messages)
        
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "max_tokens": 4096
                }
            )
            response.raise_for_status()
            data = response.json()
            
            text = data["choices"][0]["message"]["content"]
            self.messages.append({"role": "assistant", "content": text})
            
            return ChatResponse(text=text, raw=data)


# ============ SPEECH TO TEXT ============

@dataclass
class TranscriptionResult:
    """Result from speech-to-text"""
    text: str


class OpenAISpeechToText:
    """
    Drop-in replacement for emergentintegrations.llm.openai.OpenAISpeechToText
    Uses OpenAI Whisper API directly.
    """
    
    def __init__(self, api_key: str):
        self.api_key = api_key
    
    async def transcribe(
        self,
        file,
        model: str = "whisper-1",
        language: str = "es",
        response_format: str = "json"
    ) -> TranscriptionResult:
        """Transcribe audio file using Whisper"""
        # Use OPENAI_API_KEY if available, fallback to EMERGENT_API_KEY
        api_key = os.environ.get('OPENAI_API_KEY') or os.environ.get('EMERGENT_API_KEY') or self.api_key
        async with httpx.AsyncClient(timeout=120.0) as client:
            # Read file content
            file_content = file.read()
            file_name = getattr(file, 'name', 'audio.mp3')
            
            response = await client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={
                    "Authorization": f"Bearer {api_key}"
                },
                files={
                    "file": (file_name, file_content, "audio/mpeg")
                },
                data={
                    "model": model,
                    "language": language,
                    "response_format": response_format
                }
            )
            response.raise_for_status()
            data = response.json()
            
            return TranscriptionResult(text=data.get("text", ""))


# ============ TEXT TO SPEECH ============

class OpenAITextToSpeech:
    """
    Drop-in replacement for emergentintegrations.llm.openai.OpenAITextToSpeech
    Uses OpenAI TTS API directly.
    """
    
    def __init__(self, api_key: str):
        self.api_key = api_key
    
    async def generate_speech(
        self,
        text: str,
        model: str = "tts-1",
        voice: str = "nova"
    ) -> bytes:
        """Generate speech from text"""
        # Use OPENAI_API_KEY if available, fallback to EMERGENT_API_KEY
        api_key = os.environ.get('OPENAI_API_KEY') or os.environ.get('EMERGENT_API_KEY') or self.api_key
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/audio/speech",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": model,
                    "input": text,
                    "voice": voice
                }
            )
            response.raise_for_status()
            
            return response.content


# ============ STRIPE CHECKOUT ============

@dataclass
class CheckoutSessionRequest:
    """Request to create checkout session"""
    amount: float
    currency: str
    success_url: str
    cancel_url: str
    metadata: Optional[Dict] = None


@dataclass
class CheckoutSessionResponse:
    """Response from checkout session creation"""
    session_id: str
    checkout_url: str


@dataclass
class CheckoutStatus:
    """Status of a checkout session"""
    session_id: str
    payment_status: str
    metadata: Optional[Dict] = None


@dataclass
class WebhookResponse:
    """Response from webhook handling"""
    event_type: str
    session_id: str
    payment_status: str
    metadata: Optional[Dict] = None


class StripeCheckout:
    """
    Drop-in replacement for emergentintegrations.payments.stripe.checkout.StripeCheckout
    Uses Stripe API directly.
    """
    
    def __init__(self, api_key: str, webhook_url: str = ""):
        self.api_key = api_key
        self.webhook_url = webhook_url
        self.webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    
    async def create_session(self, request: CheckoutSessionRequest) -> CheckoutSessionResponse:
        """Create a Stripe checkout session"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Convert amount to cents
            amount_cents = int(request.amount * 100)
            
            data = {
                "mode": "payment",
                "payment_method_types[]": "card",
                "line_items[0][price_data][currency]": request.currency,
                "line_items[0][price_data][unit_amount]": str(amount_cents),
                "line_items[0][price_data][product_data][name]": "AIMedPlanner Subscription",
                "line_items[0][quantity]": "1",
                "success_url": request.success_url,
                "cancel_url": request.cancel_url
            }
            
            # Add metadata
            if request.metadata:
                for key, value in request.metadata.items():
                    data[f"metadata[{key}]"] = str(value)
            
            response = await client.post(
                "https://api.stripe.com/v1/checkout/sessions",
                headers={
                    "Authorization": f"Bearer {self.api_key}"
                },
                data=data
            )
            response.raise_for_status()
            result = response.json()
            
            return CheckoutSessionResponse(
                session_id=result["id"],
                checkout_url=result["url"]
            )
    
    async def get_checkout_status(self, session_id: str) -> CheckoutStatus:
        """Get status of a checkout session"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"https://api.stripe.com/v1/checkout/sessions/{session_id}",
                headers={
                    "Authorization": f"Bearer {self.api_key}"
                }
            )
            response.raise_for_status()
            result = response.json()
            
            return CheckoutStatus(
                session_id=result["id"],
                payment_status=result.get("payment_status", "unpaid"),
                metadata=result.get("metadata")
            )
    
    async def handle_webhook(self, body: bytes, signature: str) -> WebhookResponse:
        """Handle Stripe webhook"""
        import stripe
        stripe.api_key = self.api_key
        
        try:
            event = stripe.Webhook.construct_event(
                body, signature, self.webhook_secret
            )
        except Exception as e:
            # If no secret or validation fails, parse directly
            import json
            event = json.loads(body)
        
        event_type = event.get("type", "")
        data = event.get("data", {}).get("object", {})
        
        return WebhookResponse(
            event_type=event_type,
            session_id=data.get("id", ""),
            payment_status=data.get("payment_status", "unpaid"),
            metadata=data.get("metadata")
        )
