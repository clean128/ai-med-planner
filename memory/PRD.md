# AIMedPlanner - Product Requirements Document

## Original Problem Statement
Build a comprehensive medical CRM platform with AI-powered assistants for patient communication via WhatsApp and Voice.

## Core Requirements
1. **Multi-tenant CRM** - Support multiple clinics with isolated data
2. **WhatsApp Integration** - AI chatbot (Gina) for patient communication
3. **Voice AI Integration** - Voice assistant (Luna) using Retell.ai
4. **Unified Knowledge Base** - Single source of truth for both channels
5. **Appointment Management** - Scheduling, reminders, calendar sync
6. **Lead Management** - Track patient inquiries and conversions

## User Personas
- **Clinic Administrators**: Manage settings, view analytics, configure AI
- **Clinic Staff**: Handle appointments, respond to patients
- **Patients**: Book appointments, get information via WhatsApp/Voice

## Tech Stack
- **Backend**: FastAPI (Python)
- **Frontend**: React
- **Database**: MongoDB
- **AI/LLM**: Anthropic Claude (via Emergent)
- **WhatsApp**: Meta Business API
- **Voice**: Retell.ai + ElevenLabs voices

---

## What's Been Implemented

### Voice AI (Completed - Dec 2025)
- [x] Retell.ai integration with Custom LLM WebSocket
- [x] Shared knowledge base with WhatsApp bot
- [x] Voice call recording and transcript storage
- [x] Browser-based test widget for development
- [x] ElevenLabs voice integration (Hailey - Spanish Latin America)

### WhatsApp Bot (Completed)
- [x] Meta WhatsApp Business API integration
- [x] AI responses using Claude
- [x] Message history storage
- [x] Lead creation from conversations

### Core CRM (Completed)
- [x] Multi-tenant clinic management
- [x] Appointment scheduling system
- [x] Lead tracking and management
- [x] User authentication (JWT + Google OAuth)

---

## Known Issues

### P0 - Critical
1. **Production Deployment Pending** - Preview has bug fixes not deployed to production
2. ~~Voice sounds robotic~~ - FIXED: Updated to ElevenLabs voice

### P1 - High Priority
1. **PielClinic WhatsApp Broken** - Invalid token, needs user to provide new credentials

### P2 - Medium Priority
1. **Google Calendar Disconnected** - Needs user to re-authenticate

---

## Prioritized Backlog

### P0 - Deploy to Production
- Guide user to deploy pending fixes

### P1 - Productionize Voice AI
- Add paid phone number in Retell dashboard
- Configure warm transfer destination
- Build UI for unified conversation history (voice + text)
- Add audio player for call recordings

### P2 - Infrastructure
- Zero-friction onboarding flow
- PWA implementation
- server.py monolith refactoring

---

## API Endpoints

### Voice AI
- `POST /api/voice/retell/webhook` - Retell lifecycle events
- `WS /api/voice/retell/llm/{call_id}` - Custom LLM WebSocket
- `POST /api/voice/retell/web-call` - Create browser test call
- `GET /api/voice/retell/test-widget/{clinic_id}` - HTML test widget

### WhatsApp
- `POST /api/whatsapp/webhook` - Meta webhook receiver
- `GET /api/whatsapp/webhook` - Webhook verification

---

## Database Collections
- `clinics` - Clinic configurations
- `leads` - Patient leads
- `appointments` - Scheduled appointments
- `messages` - Conversation history (WhatsApp + Voice)
- `voice_calls` - Voice call metadata
- `voice_conversations` - Voice conversation turns
- `voice_configs` - Per-clinic voice settings

---

## Environment Variables Required
- `MONGO_URL` - MongoDB connection
- `EMERGENT_LLM_KEY` - Claude API access
- `META_WHATSAPP_TOKEN` - WhatsApp Business API
- `META_PHONE_NUMBER_ID` - WhatsApp phone ID
- `RETELL_API_KEY` - Retell.ai API key

---

## Files of Reference
- `/app/backend/routers/voice_retell.py` - Voice AI logic
- `/app/backend/server.py` - Main backend (monolith)
- `/app/backend/.env` - Environment configuration
