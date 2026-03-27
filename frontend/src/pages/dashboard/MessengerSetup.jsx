import React, { useState, useEffect } from 'react';
import DashboardLayout from '../../components/DashboardLayout';
import { MessageCircle, Instagram, Facebook, CheckCircle, AlertCircle, Settings, Copy, ExternalLink, Loader2, ChevronRight, Send, UserPlus } from 'lucide-react';

const API = process.env.REACT_APP_BACKEND_URL;

export default function MessengerSetup() {
  const [settings, setSettings] = useState({
    enabled: false,
    page_id: '',
    page_access_token: '',
    instagram_account_id: '',
    auto_reply: true,
    use_ai: true
  });
  const [saving, setSaving] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [selectedConv, setSelectedConv] = useState(null);
  const [messages, setMessages] = useState([]);
  const [newMessage, setNewMessage] = useState('');
  const [activeTab, setActiveTab] = useState('setup');
  const [addingToFollowUp, setAddingToFollowUp] = useState(false);
  const messagesEndRef = React.useRef(null);

  const webhookUrl = 'https://aimedplanner.com/api/webhook/messenger';
  const verifyToken = 'aimedplanner_messenger_verify';

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    fetchSettings();
    fetchConversations();
  }, []);

  const fetchSettings = async () => {
    try {
      const token = localStorage.getItem('token');
      const clinicId = localStorage.getItem('clinicId');
      console.log('📱 Fetching messenger settings for clinic:', clinicId);
      if (!clinicId) {
        console.error('❌ No clinicId found in localStorage');
        return;
      }
      const response = await fetch(`${API}/api/clinic/${clinicId}/messenger-settings`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (response.ok) {
        const data = await response.json();
        console.log('✅ Messenger settings loaded:', data);
        setSettings(prev => ({ ...prev, ...data }));
      } else {
        console.error('❌ Failed to fetch settings:', response.status);
      }
    } catch (error) {
      console.error('Error:', error);
    }
  };

  const fetchConversations = async () => {
    try {
      const token = localStorage.getItem('token');
      const clinicId = localStorage.getItem('clinicId');
      const response = await fetch(`${API}/api/clinic/${clinicId}/messenger-conversations`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (response.ok) {
        const data = await response.json();
        // Map API response to expected format - use sender_id for conversation grouping
        const mappedConvs = (data.conversations || []).map(c => ({
          ...c,
          id: c.sender_id || c.conversation_id || c.message_id || c.id,
          sender_id: c.sender_id,
          conversation_id: c.conversation_id,
          user_name: c.sender_name || 'Usuario',
          channel: c.platform || 'facebook',
          last_message: c.message || c.text || ''
        }));
        setConversations(mappedConvs);
      }
    } catch (error) {
      console.error('Error:', error);
    }
  };

  const fetchMessages = async (conversationId) => {
    try {
      const token = localStorage.getItem('token');
      const clinicId = localStorage.getItem('clinicId');
      const response = await fetch(`${API}/api/clinic/${clinicId}/messenger-messages/${conversationId}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (response.ok) {
        const data = await response.json();
        setMessages(data.messages || []);
      }
    } catch (error) {
      console.error('Error:', error);
    }
  };

  const saveSettings = async () => {
    setSaving(true);
    try {
      const token = localStorage.getItem('token');
      const clinicId = localStorage.getItem('clinicId');
      const response = await fetch(`${API}/api/clinic/${clinicId}/messenger-settings`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(settings)
      });
      if (response.ok) {
        alert('✅ Configuración guardada');
      }
    } catch (error) {
      alert('❌ Error guardando configuración');
    } finally {
      setSaving(false);
    }
  };

  const copyToClipboard = (text) => {
    navigator.clipboard.writeText(text);
    alert('Copiado');
  };

  const selectConversation = (conv) => {
    setSelectedConv(conv);
    // Try sender_id first (more reliable), fallback to conversation_id or id
    const lookupId = conv.sender_id || conv.conversation_id || conv.id;
    fetchMessages(lookupId);
  };

  const sendMessage = async () => {
    if (!newMessage.trim() || !selectedConv) return;
    
    const messageText = newMessage.trim();
    
    // Optimistic update - show message immediately in UI
    const optimisticMsg = {
      id: `temp-${Date.now()}`,
      message: messageText,
      text: messageText,
      content: messageText,
      is_from_user: false,
      is_ai: false,
      created_at: new Date().toISOString()
    };
    setMessages(prev => [...prev, optimisticMsg]);
    setNewMessage('');
    
    try {
      const token = localStorage.getItem('token');
      const clinicId = localStorage.getItem('clinicId');
      const response = await fetch(`${API}/api/clinic/${clinicId}/messenger-send?sender_id=${selectedConv.sender_id}&message=${encodeURIComponent(messageText)}`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      
      if (response.ok) {
        // Refresh messages from server to get the real saved message
        const lookupId = selectedConv.sender_id || selectedConv.conversation_id || selectedConv.id;
        setTimeout(() => fetchMessages(lookupId), 500);
      }
    } catch (error) {
      console.error('Error:', error);
    }
  };

  const addToFollowUp = async (conv) => {
    if (!conv) return;
    
    setAddingToFollowUp(true);
    try {
      const token = localStorage.getItem('token');
      const clinicId = localStorage.getItem('clinicId');
      
      const response = await fetch(`${API}/api/clinic/${clinicId}/messenger-add-to-followup`, {
        method: 'POST',
        headers: { 
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          sender_id: conv.sender_id,
          sender_name: conv.user_name || conv.sender_name
        })
      });
      
      const data = await response.json();
      
      if (data.success) {
        alert(`✅ ${data.lead_name} agregado a Follow-up!\nTeléfono: ${data.lead_phone}\nSe enviará mensaje Day 0.`);
        fetchConversations(); // Refresh to show "En Follow-up" badge
      } else if (data.error === 'no_phone') {
        const phone = prompt('No se encontró teléfono en la conversación.\nIngresa el teléfono manualmente:');
        if (phone) {
          // Retry with manual phone
          const retryResponse = await fetch(`${API}/api/clinic/${clinicId}/messenger-add-to-followup`, {
            method: 'POST',
            headers: { 
              'Authorization': `Bearer ${token}`,
              'Content-Type': 'application/json'
            },
            body: JSON.stringify({
              sender_id: conv.sender_id,
              sender_name: conv.user_name || conv.sender_name,
              phone: phone
            })
          });
          const retryData = await retryResponse.json();
          if (retryData.success) {
            alert(`✅ ${retryData.lead_name} agregado a Follow-up!`);
            fetchConversations();
          } else {
            alert(`❌ Error: ${retryData.message || 'No se pudo agregar'}`);
          }
        }
      } else if (data.error === 'already_in_followup') {
        alert(`ℹ️ Este lead ya está en Follow-up.\nEstado actual: ${data.existing_status}`);
      } else {
        alert(`❌ Error: ${data.message || 'No se pudo agregar a Follow-up'}`);
      }
    } catch (error) {
      console.error('Error:', error);
      alert('❌ Error al agregar a Follow-up');
    } finally {
      setAddingToFollowUp(false);
    }
  };

  return (
    <DashboardLayout title="Instagram & Facebook">
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
              <div className="w-10 h-10 bg-gradient-to-r from-purple-500 to-pink-500 rounded-xl flex items-center justify-center">
                <Instagram className="w-6 h-6 text-white" />
              </div>
              Instagram & Facebook DMs
            </h1>
            <p className="text-gray-600 mt-1">Responde automáticamente mensajes de Instagram y Facebook</p>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex space-x-4 border-b">
          <button
            onClick={() => setActiveTab('setup')}
            className={`pb-3 px-4 font-medium ${activeTab === 'setup' ? 'border-b-2 border-purple-500 text-purple-600' : 'text-gray-500'}`}
          >
            <Settings className="w-4 h-4 inline mr-2" />
            Configuración
          </button>
          <button
            onClick={() => setActiveTab('conversations')}
            className={`pb-3 px-4 font-medium ${activeTab === 'conversations' ? 'border-b-2 border-purple-500 text-purple-600' : 'text-gray-500'}`}
          >
            <MessageCircle className="w-4 h-4 inline mr-2" />
            Conversaciones
          </button>
        </div>

        {activeTab === 'setup' ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Setup Guide */}
            <div className="bg-white rounded-xl shadow-sm border p-6 space-y-6">
              <h2 className="font-semibold text-lg">Guía de Configuración</h2>
              
              <div className="space-y-4">
                <div className="p-4 bg-purple-50 rounded-lg">
                  <p className="font-medium text-purple-800 mb-2">1. Crear App en Meta for Developers</p>
                  <a
                    href="https://developers.facebook.com/apps"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-purple-600 hover:underline flex items-center"
                  >
                    developers.facebook.com/apps
                    <ExternalLink className="w-4 h-4 ml-1" />
                  </a>
                </div>

                <div className="p-4 bg-gray-50 rounded-lg">
                  <p className="font-medium text-gray-800 mb-2">2. Agregar producto "Messenger"</p>
                  <ul className="list-disc list-inside text-sm text-gray-600 space-y-1">
                    <li>En tu app, busca "Messenger" y haz clic en "Configurar"</li>
                    <li>Conecta tu Página de Facebook</li>
                    <li>Genera un Page Access Token</li>
                  </ul>
                </div>

                <div className="p-4 bg-gray-50 rounded-lg">
                  <p className="font-medium text-gray-800 mb-2">3. Configurar Instagram (opcional)</p>
                  <ul className="list-disc list-inside text-sm text-gray-600 space-y-1">
                    <li>Tu Instagram debe ser cuenta Profesional/Business</li>
                    <li>Debe estar conectado a tu Página de Facebook</li>
                    <li>Habilita "Permitir acceso a mensajes" en Instagram</li>
                  </ul>
                </div>

                <div className="p-4 bg-gray-50 rounded-lg">
                  <p className="font-medium text-gray-800 mb-2">4. Configurar Webhook</p>
                  <div className="space-y-2">
                    <div>
                      <label className="text-xs text-gray-500">URL del Webhook</label>
                      <div className="flex">
                        <code className="flex-1 px-3 py-2 bg-white border rounded-l text-sm">{webhookUrl}</code>
                        <button
                          onClick={() => copyToClipboard(webhookUrl)}
                          className="px-3 py-2 bg-gray-100 border border-l-0 rounded-r hover:bg-gray-200"
                        >
                          <Copy className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                    <div>
                      <label className="text-xs text-gray-500">Token de Verificación</label>
                      <div className="flex">
                        <code className="flex-1 px-3 py-2 bg-white border rounded-l text-sm">{verifyToken}</code>
                        <button
                          onClick={() => copyToClipboard(verifyToken)}
                          className="px-3 py-2 bg-gray-100 border border-l-0 rounded-r hover:bg-gray-200"
                        >
                          <Copy className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                    <p className="text-xs text-gray-500">
                      Suscribir campos: <code>messages</code>, <code>messaging_postbacks</code>
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Configuration Form */}
            <div className="bg-white rounded-xl shadow-sm border p-6 space-y-6">
              <h2 className="font-semibold text-lg">Credenciales</h2>
              
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">Page ID (Facebook)</label>
                  <input
                    type="text"
                    value={settings.page_id || ''}
                    onChange={(e) => setSettings({...settings, page_id: e.target.value})}
                    placeholder="123456789012345"
                    autoComplete="off"
                    data-lpignore="true"
                    data-form-type="other"
                    className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-purple-500 bg-white text-gray-900"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">Page Access Token</label>
                  <input
                    type="text"
                    value={settings.page_access_token || ''}
                    onChange={(e) => setSettings({...settings, page_access_token: e.target.value})}
                    placeholder="EAAG..."
                    autoComplete="off"
                    data-lpignore="true"
                    data-form-type="other"
                    className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-purple-500 bg-white text-gray-900"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">Instagram Account ID (opcional)</label>
                  <input
                    type="text"
                    value={settings.instagram_account_id || ''}
                    onChange={(e) => setSettings({...settings, instagram_account_id: e.target.value})}
                    placeholder="17841..."
                    autoComplete="off"
                    data-lpignore="true"
                    data-form-type="other"
                    className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-purple-500 bg-white text-gray-900"
                  />
                  <p className="text-xs text-gray-500 mt-1">Solo si quieres responder DMs de Instagram</p>
                </div>

                <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
                  <div>
                    <p className="font-medium">Habilitar integración</p>
                    <p className="text-sm text-gray-500">Recibir y responder mensajes</p>
                  </div>
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={settings.enabled}
                      onChange={(e) => setSettings({...settings, enabled: e.target.checked})}
                      className="sr-only peer"
                    />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:ring-4 peer-focus:ring-purple-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-purple-600"></div>
                  </label>
                </div>

                <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
                  <div>
                    <p className="font-medium">Respuestas con IA</p>
                    <p className="text-sm text-gray-500">La IA responde automáticamente</p>
                  </div>
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={settings.use_ai}
                      onChange={(e) => setSettings({...settings, use_ai: e.target.checked})}
                      className="sr-only peer"
                    />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:ring-4 peer-focus:ring-purple-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-purple-600"></div>
                  </label>
                </div>

                <button
                  onClick={saveSettings}
                  disabled={saving}
                  className="w-full py-3 bg-gradient-to-r from-purple-500 to-pink-500 text-white rounded-lg font-medium hover:opacity-90 disabled:opacity-50 flex items-center justify-center"
                >
                  {saving ? <Loader2 className="w-5 h-5 animate-spin" /> : 'Guardar Configuración'}
                </button>
              </div>
            </div>
          </div>
        ) : (
          /* Conversations Tab */
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Conversations List */}
            <div className="bg-white rounded-xl shadow-sm border overflow-hidden">
              <div className="p-4 border-b bg-gray-50">
                <h3 className="font-semibold text-gray-900">Conversaciones</h3>
                <p className="text-xs text-gray-500 mt-1">
                  {conversations.filter(c => c.is_new).length} nuevos • {conversations.filter(c => !c.is_new).length} contactados
                </p>
              </div>
              <div className="divide-y max-h-[500px] overflow-y-auto">
                {conversations.map(conv => (
                  <div
                    key={conv.id || conv.sender_id}
                    onClick={() => selectConversation(conv)}
                    className={`p-4 cursor-pointer hover:bg-gray-50 ${selectedConv?.id === conv.id ? 'bg-purple-50' : ''}`}
                  >
                    <div className="flex items-center gap-3">
                      <div className="relative">
                        <div className={`w-10 h-10 rounded-full flex items-center justify-center ${conv.channel === 'instagram' || conv.platform === 'instagram' ? 'bg-gradient-to-r from-purple-500 to-pink-500' : 'bg-blue-500'}`}>
                          {(conv.channel === 'instagram' || conv.platform === 'instagram') ? <Instagram className="w-5 h-5 text-white" /> : <Facebook className="w-5 h-5 text-white" />}
                        </div>
                        {conv.is_new && (
                          <span className="absolute -top-1 -right-1 w-3 h-3 bg-green-500 rounded-full border-2 border-white"></span>
                        )}
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <p className="font-medium text-gray-900">{conv.user_name || conv.sender_name || 'Usuario'}</p>
                          {conv.is_new && (
                            <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">Nuevo</span>
                          )}
                          {conv.in_follow_up && (
                            <span className="text-xs bg-purple-100 text-purple-700 px-2 py-0.5 rounded-full">En Follow-up</span>
                          )}
                          {conv.is_lead && !conv.in_follow_up && (
                            <span className="text-xs bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full">Lead</span>
                          )}
                        </div>
                        <p className="text-sm text-gray-600 truncate">{conv.last_message || conv.message || ''}</p>
                        <div className="flex items-center gap-2 mt-1">
                          <p className="text-xs text-gray-400 capitalize">{conv.channel || conv.platform}</p>
                          {conv.message_count > 1 && (
                            <span className="text-xs bg-gray-200 text-gray-600 px-2 py-0.5 rounded-full">{conv.message_count} msgs</span>
                          )}
                          {conv.has_ai_response && (
                            <span className="text-xs">🤖</span>
                          )}
                          {/* Add to Follow-up button */}
                          {!conv.in_follow_up && (
                            <button
                              onClick={(e) => { e.stopPropagation(); addToFollowUp(conv); }}
                              disabled={addingToFollowUp}
                              className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full hover:bg-green-200 flex items-center gap-1"
                            >
                              <UserPlus className="w-3 h-3" />
                              Follow-up
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
                {conversations.length === 0 && (
                  <div className="p-8 text-center text-gray-500">
                    <MessageCircle className="w-12 h-12 mx-auto mb-3 opacity-50" />
                    <p>No hay conversaciones aún</p>
                  </div>
                )}
              </div>
            </div>

            {/* Chat View */}
            <div className="lg:col-span-2 bg-white rounded-xl shadow-sm border flex flex-col h-[500px]">
              {selectedConv ? (
                <>
                  <div className="p-4 border-b flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className={`w-10 h-10 rounded-full flex items-center justify-center ${selectedConv.channel === 'instagram' ? 'bg-gradient-to-r from-purple-500 to-pink-500' : 'bg-blue-500'}`}>
                        {selectedConv.channel === 'instagram' ? <Instagram className="w-5 h-5 text-white" /> : <Facebook className="w-5 h-5 text-white" />}
                      </div>
                      <div>
                        <p className="font-medium">{selectedConv.user_name}</p>
                        <p className="text-xs text-gray-500 capitalize">{selectedConv.channel}</p>
                      </div>
                    </div>
                    {/* Add to Follow-up button in chat header */}
                    {!selectedConv.in_follow_up && (
                      <button
                        onClick={() => addToFollowUp(selectedConv)}
                        disabled={addingToFollowUp}
                        className="px-3 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50 flex items-center gap-2"
                      >
                        {addingToFollowUp ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          <UserPlus className="w-4 h-4" />
                        )}
                        Agregar a Follow-up
                      </button>
                    )}
                    {selectedConv.in_follow_up && (
                      <span className="px-3 py-2 bg-purple-100 text-purple-700 rounded-lg text-sm font-medium flex items-center gap-2">
                        <CheckCircle className="w-4 h-4" />
                        En Follow-up
                      </span>
                    )}
                  </div>
                  
                  <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-gray-50">
                    {messages.length === 0 ? (
                      <div className="text-center text-gray-500 py-8">
                        <p>No hay mensajes</p>
                      </div>
                    ) : (
                      messages.map((msg, idx) => (
                        <div key={msg.id || idx} className={`flex ${msg.is_from_user ? 'justify-start' : 'justify-end'}`}>
                          <div className={`max-w-[70%] px-4 py-2 rounded-2xl ${msg.is_from_user ? 'bg-white border text-gray-900' : 'bg-purple-600 text-white'}`}>
                            <p className="text-sm whitespace-pre-wrap">{msg.message || msg.text || msg.content || '[Sin contenido]'}</p>
                            <p className={`text-xs mt-1 ${msg.is_from_user ? 'text-gray-400' : 'opacity-70'}`}>
                              {msg.is_ai && '🤖 IA • '}
                              {msg.created_at && new Date(msg.created_at).toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' })}
                            </p>
                          </div>
                        </div>
                      ))
                    )}
                    <div ref={messagesEndRef} />
                  </div>
                  
                  <div className="p-4 border-t">
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={newMessage}
                        onChange={(e) => setNewMessage(e.target.value)}
                        placeholder="Escribe un mensaje..."
                        className="flex-1 px-4 py-2 border rounded-full focus:ring-2 focus:ring-purple-500"
                        onKeyPress={(e) => e.key === 'Enter' && sendMessage()}
                      />
                      <button
                        onClick={sendMessage}
                        className="w-10 h-10 bg-purple-600 rounded-full flex items-center justify-center text-white hover:bg-purple-700"
                      >
                        <Send className="w-5 h-5" />
                      </button>
                    </div>
                  </div>
                </>
              ) : (
                <div className="flex-1 flex items-center justify-center text-gray-500">
                  <div className="text-center">
                    <MessageCircle className="w-16 h-16 mx-auto mb-4 opacity-50" />
                    <p>Selecciona una conversación</p>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
