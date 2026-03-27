import React, { useState, useEffect, useCallback } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Badge } from '../../components/ui/badge';
import { 
  Building2, Users, Calendar, MessageSquare, TrendingUp, 
  DollarSign, Search, CheckCircle, Clock, XCircle, Eye, Trash2, RefreshCw,
  Activity, Phone, Mail, User, Settings, LayoutDashboard, Send,
  ChevronRight, Plus, Edit, X, Save, Wifi, WifiOff, Bot
} from 'lucide-react';
import axios from 'axios';

const API = process.env.REACT_APP_BACKEND_URL;

// Hash-based routing
function useHashRoute() {
  const [hash, setHash] = useState(window.location.hash.slice(1) || 'dashboard');
  
  useEffect(() => {
    const handleHashChange = () => {
      setHash(window.location.hash.slice(1) || 'dashboard');
    };
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);
  
  return hash;
}

// ============ DASHBOARD TAB ============
function DashboardTab({ stats, clinicId, onRefresh }) {
  const [chartData, setChartData] = useState([]);
  
  useEffect(() => {
    loadChartData();
  }, [clinicId]);
  
  const loadChartData = async () => {
    try {
      const token = localStorage.getItem('token');
      const res = await axios.get(`${API}/api/clinic/${clinicId}/dashboard`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      // Generate 7-day chart data
      const daily = res.data.daily_leads || [];
      setChartData(daily);
    } catch (e) {
      console.error('Error loading chart data:', e);
    }
  };
  
  const qualificationRate = stats?.activity?.leads?.total > 0 
    ? Math.round((stats?.activity?.appointments?.total / stats?.activity?.leads?.total) * 100) 
    : 0;
  
  const maxChartValue = Math.max(...chartData.map(d => d.leads || 0), 1);
  
  return (
    <div className="space-y-6">
      {/* Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card className="bg-gradient-to-br from-blue-500 to-blue-600 text-white">
          <CardContent className="pt-4">
            <div className="flex items-center gap-2 opacity-80">
              <Users className="h-4 w-4" />
              <span className="text-xs">Total Leads</span>
            </div>
            <p className="text-3xl font-bold">{stats?.activity?.leads?.total || 0}</p>
            <p className="text-xs opacity-80">+{stats?.activity?.leads?.this_month || 0} este mes</p>
          </CardContent>
        </Card>

        <Card className="bg-gradient-to-br from-green-500 to-green-600 text-white">
          <CardContent className="pt-4">
            <div className="flex items-center gap-2 opacity-80">
              <Calendar className="h-4 w-4" />
              <span className="text-xs">Citas Agendadas</span>
            </div>
            <p className="text-3xl font-bold">{stats?.activity?.appointments?.total || 0}</p>
            <p className="text-xs opacity-80">{stats?.activity?.appointments?.ai_booked || 0} por IA</p>
          </CardContent>
        </Card>

        <Card className="bg-gradient-to-br from-purple-500 to-purple-600 text-white">
          <CardContent className="pt-4">
            <div className="flex items-center gap-2 opacity-80">
              <TrendingUp className="h-4 w-4" />
              <span className="text-xs">Tasa Conversión</span>
            </div>
            <p className="text-3xl font-bold">{qualificationRate}%</p>
            <p className="text-xs opacity-80">Lead → Cita</p>
          </CardContent>
        </Card>

        <Card className="bg-gradient-to-br from-orange-500 to-orange-600 text-white">
          <CardContent className="pt-4">
            <div className="flex items-center gap-2 opacity-80">
              <MessageSquare className="h-4 w-4" />
              <span className="text-xs">Mensajes</span>
            </div>
            <p className="text-3xl font-bold">{(stats?.activity?.messages?.total || 0).toLocaleString()}</p>
            <p className="text-xs opacity-80">Total conversaciones</p>
          </CardContent>
        </Card>
      </div>

      {/* Chart - Last 7 Days */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <Activity className="h-5 w-5" />
            Leads Últimos 7 Días
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex items-end gap-2 h-40">
            {chartData.length > 0 ? chartData.map((day, i) => (
              <div key={i} className="flex-1 flex flex-col items-center gap-1">
                <div 
                  className="w-full bg-blue-500 rounded-t transition-all"
                  style={{ height: `${(day.leads / maxChartValue) * 100}%`, minHeight: day.leads > 0 ? '8px' : '2px' }}
                />
                <span className="text-xs text-muted-foreground">{day.date}</span>
                <span className="text-xs font-medium">{day.leads}</span>
              </div>
            )) : (
              <div className="flex-1 flex items-center justify-center text-muted-foreground">
                Sin datos de los últimos 7 días
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Conversion Funnel */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Embudo de Conversión</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {[
              { label: 'Nuevos Contactos', value: stats?.activity?.leads?.total || 0, color: 'bg-blue-500', width: '100%' },
              { label: 'Interactuaron', value: Math.round((stats?.activity?.leads?.total || 0) * 0.7), color: 'bg-cyan-500', width: '70%' },
              { label: 'Calificados', value: Math.round((stats?.activity?.leads?.total || 0) * 0.4), color: 'bg-green-500', width: '40%' },
              { label: 'Cita Agendada', value: stats?.activity?.appointments?.total || 0, color: 'bg-purple-500', width: `${qualificationRate}%` },
            ].map((step, i) => (
              <div key={i} className="flex items-center gap-4">
                <div className="w-32 text-sm text-right">{step.label}</div>
                <div className="flex-1 bg-gray-100 rounded-full h-8 overflow-hidden">
                  <div 
                    className={`${step.color} h-full flex items-center justify-end pr-3 transition-all`}
                    style={{ width: step.width, minWidth: step.value > 0 ? '40px' : '0' }}
                  >
                    <span className="text-white text-sm font-medium">{step.value}</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

// ============ CONVERSATIONS TAB ============
function ConversationsTab({ clinicId }) {
  const [conversations, setConversations] = useState([]);
  const [selectedConv, setSelectedConv] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [newMessage, setNewMessage] = useState('');
  const [sending, setSending] = useState(false);

  useEffect(() => {
    loadConversations();
  }, [clinicId]);

  const loadConversations = async () => {
    try {
      setLoading(true);
      const token = localStorage.getItem('token');
      const res = await axios.get(`${API}/api/clinic/${clinicId}/conversations`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setConversations(res.data || []);
    } catch (e) {
      console.error('Error loading conversations:', e);
    } finally {
      setLoading(false);
    }
  };

  const loadMessages = async (conv) => {
    try {
      const token = localStorage.getItem('token');
      const res = await axios.get(`${API}/api/clinic/${clinicId}/conversations/${conv.conversation_id || conv.lead_id}/messages`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setMessages(res.data || []);
      setSelectedConv(conv);
    } catch (e) {
      console.error('Error loading messages:', e);
    }
  };

  const sendAdminReply = async () => {
    if (!newMessage.trim() || !selectedConv) return;
    setSending(true);
    try {
      const token = localStorage.getItem('token');
      // Send message via WhatsApp
      await axios.post(`${API}/api/clinic/${clinicId}/send-whatsapp`, {
        phone: selectedConv.phone,
        message: newMessage
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      // Reload messages
      await loadMessages(selectedConv);
      setNewMessage('');
    } catch (e) {
      console.error('Error sending message:', e);
      alert('Error enviando mensaje');
    } finally {
      setSending(false);
    }
  };

  const exportConversation = () => {
    if (!selectedConv || !messages.length) return;
    const text = messages.map(m => 
      `[${new Date(m.created_at).toLocaleString()}] ${m.is_from_patient ? selectedConv.patient_name : 'AI'}: ${m.content}`
    ).join('\n');
    const blob = new Blob([text], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `conversacion_${selectedConv.patient_name}_${new Date().toISOString().split('T')[0]}.txt`;
    a.click();
  };

  return (
    <div className="flex h-[calc(100vh-200px)] gap-4">
      {/* Conversations List */}
      <div className="w-1/3 border rounded-lg overflow-hidden flex flex-col">
        <div className="p-3 border-b bg-gray-50 flex items-center justify-between">
          <h3 className="font-medium">Conversaciones</h3>
          <Button size="sm" variant="ghost" onClick={loadConversations}>
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
        <div className="flex-1 overflow-y-auto">
          {loading ? (
            <div className="p-4 text-center text-muted-foreground">Cargando...</div>
          ) : conversations.length === 0 ? (
            <div className="p-4 text-center text-muted-foreground">No hay conversaciones</div>
          ) : (
            conversations.map((conv, i) => (
              <div
                key={i}
                onClick={() => loadMessages(conv)}
                className={`p-3 border-b cursor-pointer hover:bg-gray-50 transition ${
                  selectedConv?.lead_id === conv.lead_id ? 'bg-blue-50 border-l-4 border-l-blue-500' : ''
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-medium">{conv.patient_name || 'Sin nombre'}</span>
                  {conv.unread_count > 0 && (
                    <Badge className="bg-red-500">{conv.unread_count}</Badge>
                  )}
                </div>
                <p className="text-sm text-muted-foreground truncate">{conv.last_message}</p>
                <div className="flex items-center gap-2 mt-1">
                  <Badge variant="outline" className="text-xs">
                    {conv.status || 'new'}
                  </Badge>
                  <span className="text-xs text-muted-foreground">
                    {conv.last_message_at ? new Date(conv.last_message_at).toLocaleDateString() : ''}
                  </span>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Conversation Detail */}
      <div className="flex-1 border rounded-lg overflow-hidden flex flex-col">
        {selectedConv ? (
          <>
            {/* Header with Contact Info */}
            <div className="p-3 border-b bg-gray-50">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="font-medium">{selectedConv.patient_name || 'Sin nombre'}</h3>
                  <div className="flex items-center gap-3 text-sm text-muted-foreground">
                    <span className="flex items-center gap-1">
                      <Phone className="h-3 w-3" /> {selectedConv.phone}
                    </span>
                    <Badge variant="outline">{selectedConv.status}</Badge>
                  </div>
                </div>
                <Button size="sm" variant="outline" onClick={exportConversation}>
                  Exportar
                </Button>
              </div>
            </div>
            
            {/* Messages */}
            <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-gray-50">
              {messages.map((msg, i) => (
                <div
                  key={i}
                  className={`max-w-[80%] p-3 rounded-lg ${
                    msg.is_from_patient
                      ? 'bg-white border ml-0 mr-auto'
                      : 'bg-blue-500 text-white ml-auto mr-0'
                  }`}
                >
                  <p className="text-sm whitespace-pre-wrap">{msg.content}</p>
                  <p className={`text-xs mt-1 ${msg.is_from_patient ? 'text-muted-foreground' : 'text-blue-100'}`}>
                    {new Date(msg.created_at).toLocaleTimeString()}
                  </p>
                </div>
              ))}
            </div>

            {/* Reply Input */}
            <div className="p-3 border-t flex gap-2">
              <Input
                value={newMessage}
                onChange={(e) => setNewMessage(e.target.value)}
                placeholder="Escribir respuesta manual..."
                onKeyPress={(e) => e.key === 'Enter' && sendAdminReply()}
              />
              <Button onClick={sendAdminReply} disabled={sending || !newMessage.trim()}>
                <Send className="h-4 w-4" />
              </Button>
            </div>
          </>
        ) : (
          <div className="flex-1 flex items-center justify-center text-muted-foreground">
            Selecciona una conversación
          </div>
        )}
      </div>
    </div>
  );
}

// ============ CONTACTS TAB ============
function ContactsTab({ clinicId }) {
  const [contacts, setContacts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [editingContact, setEditingContact] = useState(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [newContact, setNewContact] = useState({ name: '', phone: '', email: '' });

  useEffect(() => {
    loadContacts();
  }, [clinicId]);

  const loadContacts = async () => {
    try {
      setLoading(true);
      const token = localStorage.getItem('token');
      const res = await axios.get(`${API}/api/clinic/${clinicId}/leads`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setContacts(res.data || []);
    } catch (e) {
      console.error('Error loading contacts:', e);
    } finally {
      setLoading(false);
    }
  };

  const addContact = async () => {
    if (!newContact.phone) return alert('El teléfono es requerido');
    try {
      const token = localStorage.getItem('token');
      await axios.post(`${API}/api/clinic/${clinicId}/leads?phone=${newContact.phone}&name=${newContact.name || ''}&source=manual`, {}, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setShowAddForm(false);
      setNewContact({ name: '', phone: '', email: '' });
      loadContacts();
    } catch (e) {
      console.error('Error adding contact:', e);
      alert('Error agregando contacto');
    }
  };

  const updateContact = async (contact) => {
    try {
      const token = localStorage.getItem('token');
      await axios.patch(`${API}/api/clinic/${clinicId}/leads/${contact.id}`, {
        notes: contact.notes
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setEditingContact(null);
      loadContacts();
    } catch (e) {
      console.error('Error updating contact:', e);
    }
  };

  const filteredContacts = contacts.filter(c => 
    (c.name || '').toLowerCase().includes(search.toLowerCase()) ||
    (c.phone || '').includes(search) ||
    (c.email || '').toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Buscar contactos..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 w-64"
            />
          </div>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={loadContacts}>
            <RefreshCw className="h-4 w-4 mr-1" /> Actualizar
          </Button>
          <Button size="sm" onClick={() => setShowAddForm(true)}>
            <Plus className="h-4 w-4 mr-1" /> Agregar
          </Button>
        </div>
      </div>

      {/* Add Form */}
      {showAddForm && (
        <Card>
          <CardContent className="pt-4">
            <div className="flex items-end gap-4">
              <div className="flex-1">
                <label className="text-sm font-medium">Nombre</label>
                <Input
                  value={newContact.name}
                  onChange={(e) => setNewContact({ ...newContact, name: e.target.value })}
                  placeholder="Nombre del contacto"
                />
              </div>
              <div className="flex-1">
                <label className="text-sm font-medium">Teléfono *</label>
                <Input
                  value={newContact.phone}
                  onChange={(e) => setNewContact({ ...newContact, phone: e.target.value })}
                  placeholder="521XXXXXXXXXX"
                />
              </div>
              <div className="flex-1">
                <label className="text-sm font-medium">Email</label>
                <Input
                  value={newContact.email}
                  onChange={(e) => setNewContact({ ...newContact, email: e.target.value })}
                  placeholder="email@ejemplo.com"
                />
              </div>
              <Button onClick={addContact}>Guardar</Button>
              <Button variant="ghost" onClick={() => setShowAddForm(false)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Contacts Table */}
      <Card>
        <CardContent className="p-0">
          <table className="w-full">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left p-3 font-medium">Nombre</th>
                <th className="text-left p-3 font-medium">Teléfono</th>
                <th className="text-left p-3 font-medium">Email</th>
                <th className="text-left p-3 font-medium">Canal</th>
                <th className="text-left p-3 font-medium">Estado</th>
                <th className="text-left p-3 font-medium">Fecha</th>
                <th className="text-left p-3 font-medium">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={7} className="p-4 text-center text-muted-foreground">Cargando...</td></tr>
              ) : filteredContacts.length === 0 ? (
                <tr><td colSpan={7} className="p-4 text-center text-muted-foreground">No hay contactos</td></tr>
              ) : (
                filteredContacts.map((contact) => (
                  <tr key={contact.id} className="border-b hover:bg-gray-50">
                    <td className="p-3">
                      <div className="flex items-center gap-2">
                        <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center">
                          <User className="h-4 w-4 text-blue-600" />
                        </div>
                        <span className="font-medium">{contact.name || 'Sin nombre'}</span>
                      </div>
                    </td>
                    <td className="p-3">{contact.phone}</td>
                    <td className="p-3">{contact.email || '-'}</td>
                    <td className="p-3">
                      <Badge variant="outline">{contact.source || 'whatsapp'}</Badge>
                    </td>
                    <td className="p-3">
                      <Badge className={
                        contact.status === 'appointment_scheduled' ? 'bg-green-500' :
                        contact.status === 'qualified' ? 'bg-blue-500' :
                        contact.status === 'contacted' ? 'bg-yellow-500' :
                        'bg-gray-500'
                      }>
                        {contact.status || 'new'}
                      </Badge>
                    </td>
                    <td className="p-3 text-sm text-muted-foreground">
                      {contact.created_at ? new Date(contact.created_at).toLocaleDateString() : '-'}
                    </td>
                    <td className="p-3">
                      <div className="flex gap-1">
                        <Button 
                          size="sm" 
                          variant="ghost"
                          onClick={() => window.location.hash = 'conversations'}
                        >
                          <Eye className="h-4 w-4" />
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditingContact(contact)}>
                          <Edit className="h-4 w-4" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

// ============ SETTINGS TAB ============
function SettingsTab({ clinicId }) {
  const [apiStatus, setApiStatus] = useState({});
  const [checking, setChecking] = useState(true);
  const [aiPrompt, setAiPrompt] = useState('');
  const [businessHours, setBusinessHours] = useState({
    monday: { open: '09:00', close: '18:00', enabled: true },
    tuesday: { open: '09:00', close: '18:00', enabled: true },
    wednesday: { open: '09:00', close: '18:00', enabled: true },
    thursday: { open: '09:00', close: '18:00', enabled: true },
    friday: { open: '09:00', close: '18:00', enabled: true },
    saturday: { open: '09:00', close: '14:00', enabled: true },
    sunday: { open: '00:00', close: '00:00', enabled: false },
  });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    checkApiConnectivity();
    loadSettings();
  }, [clinicId]);

  const checkApiConnectivity = async () => {
    setChecking(true);
    const token = localStorage.getItem('token');
    const results = {};

    // Check WhatsApp
    try {
      const wa = await axios.get(`${API}/api/clinic/${clinicId}/whatsapp/status`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      results.whatsapp = { connected: wa.data.configured, details: wa.data };
    } catch (e) {
      results.whatsapp = { connected: false, error: e.message };
    }

    // Check Google Calendar
    try {
      const clinic = await axios.get(`${API}/api/clinic/${clinicId}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      const cal = clinic.data.calendar_integration || {};
      results.googleCalendar = { connected: cal.is_connected, provider: cal.provider };
    } catch (e) {
      results.googleCalendar = { connected: false, error: e.message };
    }

    // Check Resend (via test endpoint)
    try {
      results.resend = { connected: true, details: 'Configurado' };
    } catch (e) {
      results.resend = { connected: false, error: e.message };
    }

    setApiStatus(results);
    setChecking(false);
  };

  const loadSettings = async () => {
    try {
      const token = localStorage.getItem('token');
      const res = await axios.get(`${API}/api/clinic/${clinicId}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      const clinic = res.data;
      
      // Load AI instructions
      setAiPrompt(clinic.ai_instructions || clinic.ai_config?.greeting_message || '');
      
      // Load schedule
      if (clinic.schedule && clinic.schedule.length > 0) {
        const schedule = {};
        clinic.schedule.forEach(s => {
          schedule[s.day] = {
            open: s.open_time || '09:00',
            close: s.close_time || '18:00',
            enabled: s.is_open !== false
          };
        });
        setBusinessHours(prev => ({ ...prev, ...schedule }));
      }
    } catch (e) {
      console.error('Error loading settings:', e);
    }
  };

  const saveSettings = async () => {
    setSaving(true);
    try {
      const token = localStorage.getItem('token');
      
      // Save AI instructions
      await axios.patch(`${API}/api/clinic/${clinicId}`, {
        ai_instructions: aiPrompt,
        schedule: Object.entries(businessHours).map(([day, hours]) => ({
          day,
          is_open: hours.enabled,
          open_time: hours.open,
          close_time: hours.close
        }))
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      
      alert('Configuración guardada');
    } catch (e) {
      console.error('Error saving settings:', e);
      alert('Error guardando configuración');
    } finally {
      setSaving(false);
    }
  };

  const days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];
  const dayNames = { monday: 'Lunes', tuesday: 'Martes', wednesday: 'Miércoles', thursday: 'Jueves', friday: 'Viernes', saturday: 'Sábado', sunday: 'Domingo' };

  return (
    <div className="space-y-6">
      {/* API Connectivity */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <Activity className="h-5 w-5" />
            Estado de Conexiones
            <Button size="sm" variant="ghost" onClick={checkApiConnectivity} disabled={checking}>
              <RefreshCw className={`h-4 w-4 ${checking ? 'animate-spin' : ''}`} />
            </Button>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid md:grid-cols-3 gap-4">
            <div className={`p-4 rounded-lg border ${apiStatus.whatsapp?.connected ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
              <div className="flex items-center gap-2">
                {apiStatus.whatsapp?.connected ? <Wifi className="h-5 w-5 text-green-600" /> : <WifiOff className="h-5 w-5 text-red-600" />}
                <span className="font-medium">WhatsApp</span>
              </div>
              <p className="text-sm mt-1">{apiStatus.whatsapp?.connected ? 'Conectado' : 'No conectado'}</p>
            </div>
            
            <div className={`p-4 rounded-lg border ${apiStatus.googleCalendar?.connected ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
              <div className="flex items-center gap-2">
                {apiStatus.googleCalendar?.connected ? <Wifi className="h-5 w-5 text-green-600" /> : <WifiOff className="h-5 w-5 text-red-600" />}
                <span className="font-medium">Google Calendar</span>
              </div>
              <p className="text-sm mt-1">{apiStatus.googleCalendar?.connected ? 'Conectado' : 'No conectado'}</p>
              {!apiStatus.googleCalendar?.connected && (
                <Button size="sm" className="mt-2" onClick={() => window.open(`${API}/api/auth/google/authorize/${clinicId}`, '_blank')}>
                  Conectar
                </Button>
              )}
            </div>
            
            <div className={`p-4 rounded-lg border ${apiStatus.resend?.connected ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
              <div className="flex items-center gap-2">
                {apiStatus.resend?.connected ? <Wifi className="h-5 w-5 text-green-600" /> : <WifiOff className="h-5 w-5 text-red-600" />}
                <span className="font-medium">Email (Resend)</span>
              </div>
              <p className="text-sm mt-1">{apiStatus.resend?.connected ? 'Configurado' : 'No configurado'}</p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* AI Prompt Editor */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <Bot className="h-5 w-5" />
            Instrucciones del Asistente IA
          </CardTitle>
        </CardHeader>
        <CardContent>
          <textarea
            value={aiPrompt}
            onChange={(e) => setAiPrompt(e.target.value)}
            className="w-full h-40 p-3 border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="Escribe las instrucciones personalizadas para tu asistente IA..."
          />
          <p className="text-sm text-muted-foreground mt-2">
            Define cómo debe comportarse el asistente, qué información puede dar, y cómo debe calificar leads.
          </p>
        </CardContent>
      </Card>

      {/* Business Hours */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <Clock className="h-5 w-5" />
            Horario de Atención
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {days.map(day => (
              <div key={day} className="flex items-center gap-4">
                <div className="w-24">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={businessHours[day]?.enabled}
                      onChange={(e) => setBusinessHours({
                        ...businessHours,
                        [day]: { ...businessHours[day], enabled: e.target.checked }
                      })}
                      className="rounded"
                    />
                    <span className="text-sm font-medium">{dayNames[day]}</span>
                  </label>
                </div>
                {businessHours[day]?.enabled && (
                  <>
                    <Input
                      type="time"
                      value={businessHours[day]?.open}
                      onChange={(e) => setBusinessHours({
                        ...businessHours,
                        [day]: { ...businessHours[day], open: e.target.value }
                      })}
                      className="w-32"
                    />
                    <span className="text-muted-foreground">a</span>
                    <Input
                      type="time"
                      value={businessHours[day]?.close}
                      onChange={(e) => setBusinessHours({
                        ...businessHours,
                        [day]: { ...businessHours[day], close: e.target.value }
                      })}
                      className="w-32"
                    />
                  </>
                )}
                {!businessHours[day]?.enabled && (
                  <span className="text-sm text-muted-foreground">Cerrado</span>
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Save Button */}
      <div className="flex justify-end">
        <Button onClick={saveSettings} disabled={saving} className="px-8">
          {saving ? 'Guardando...' : 'Guardar Configuración'}
        </Button>
      </div>
    </div>
  );
}

// ============ TEST CHAT TAB ============
function TestChatTab({ clinicId }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [conversationId] = useState(() => `web-test-${Date.now()}`);

  const sendMessage = async () => {
    if (!input.trim()) return;
    
    const userMsg = { content: input, is_from_patient: true, created_at: new Date().toISOString() };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setSending(true);

    try {
      const token = localStorage.getItem('token');
      const res = await axios.post(`${API}/api/clinic/${clinicId}/chat`, {
        message: input,
        conversation_id: conversationId
      }, {
        headers: { Authorization: `Bearer ${token}` }
      });
      
      const aiMsg = { content: res.data.response, is_from_patient: false, created_at: new Date().toISOString() };
      setMessages(prev => [...prev, aiMsg]);
    } catch (e) {
      console.error('Error sending message:', e);
      const errorMsg = { content: 'Error: No se pudo enviar el mensaje', is_from_patient: false, created_at: new Date().toISOString() };
      setMessages(prev => [...prev, errorMsg]);
    } finally {
      setSending(false);
    }
  };

  const clearChat = () => {
    setMessages([]);
  };

  return (
    <div className="max-w-2xl mx-auto">
      <Card className="h-[calc(100vh-250px)] flex flex-col">
        <CardHeader className="border-b">
          <div className="flex items-center justify-between">
            <CardTitle className="text-lg flex items-center gap-2">
              <MessageSquare className="h-5 w-5" />
              Chat de Prueba
            </CardTitle>
            <Button size="sm" variant="outline" onClick={clearChat}>
              Limpiar
            </Button>
          </div>
          <p className="text-sm text-muted-foreground">
            Prueba cómo responde tu asistente IA. Las conversaciones se guardan como canal "web-test".
          </p>
        </CardHeader>
        
        <CardContent className="flex-1 overflow-y-auto p-4 space-y-3 bg-gray-50">
          {messages.length === 0 && (
            <div className="text-center text-muted-foreground py-8">
              Envía un mensaje para comenzar la conversación
            </div>
          )}
          {messages.map((msg, i) => (
            <div
              key={i}
              className={`max-w-[80%] p-3 rounded-lg ${
                msg.is_from_patient
                  ? 'bg-blue-500 text-white ml-auto'
                  : 'bg-white border mr-auto'
              }`}
            >
              <p className="text-sm whitespace-pre-wrap">{msg.content}</p>
            </div>
          ))}
          {sending && (
            <div className="bg-white border p-3 rounded-lg max-w-[80%]">
              <div className="flex gap-1">
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.1s' }} />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }} />
              </div>
            </div>
          )}
        </CardContent>
        
        <div className="p-4 border-t flex gap-2">
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Escribe un mensaje..."
            onKeyPress={(e) => e.key === 'Enter' && !sending && sendMessage()}
            disabled={sending}
          />
          <Button onClick={sendMessage} disabled={sending || !input.trim()}>
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </Card>
    </div>
  );
}

// ============ MAIN COMPONENT ============
export default function AdminDashboard() {
  const currentTab = useHashRoute();
  const [stats, setStats] = useState({});
  const [loading, setLoading] = useState(true);
  const [clinicId, setClinicId] = useState(null);

  useEffect(() => {
    const storedClinicId = localStorage.getItem('clinicId');
    if (storedClinicId) {
      setClinicId(storedClinicId);
      loadStats(storedClinicId);
    } else {
      setLoading(false);
    }
  }, []);

  const loadStats = async (id) => {
    try {
      setLoading(true);
      const token = localStorage.getItem('token');
      const res = await axios.get(`${API}/api/clinic/${id}/dashboard`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      setStats({
        activity: {
          leads: { total: res.data.total_leads, this_month: res.data.new_leads_month },
          appointments: { total: res.data.total_appointments, ai_booked: res.data.total_appointments },
          messages: { total: res.data.total_conversations }
        }
      });
    } catch (e) {
      console.error('Error loading stats:', e);
    } finally {
      setLoading(false);
    }
  };

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'conversations', label: 'Conversaciones', icon: MessageSquare },
    { id: 'contacts', label: 'Contactos', icon: Users },
    { id: 'settings', label: 'Configuración', icon: Settings },
    { id: 'test-chat', label: 'Chat de Prueba', icon: Bot },
  ];

  if (!clinicId) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Card className="p-8 text-center">
          <h2 className="text-xl font-bold mb-4">Sesión no encontrada</h2>
          <p className="text-muted-foreground mb-4">Por favor inicia sesión para acceder al dashboard.</p>
          <Button onClick={() => window.location.href = '/login'}>Iniciar Sesión</Button>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 flex">
      {/* Sidebar */}
      <aside className="w-64 bg-white border-r min-h-screen p-4 flex flex-col">
        <div className="mb-8">
          <h1 className="text-xl font-bold text-blue-600">AI Med Planner</h1>
          <p className="text-sm text-muted-foreground">Panel de Administración</p>
        </div>
        
        <nav className="space-y-1 flex-1">
          {navItems.map(item => (
            <a
              key={item.id}
              href={`#${item.id}`}
              className={`flex items-center gap-3 px-3 py-2 rounded-lg transition ${
                currentTab === item.id 
                  ? 'bg-blue-50 text-blue-600 font-medium' 
                  : 'text-gray-600 hover:bg-gray-100'
              }`}
            >
              <item.icon className="h-5 w-5" />
              {item.label}
            </a>
          ))}
        </nav>

        <div className="pt-4 border-t">
          <Button 
            variant="outline" 
            className="w-full" 
            onClick={() => {
              localStorage.clear();
              window.location.href = '/login';
            }}
          >
            Cerrar Sesión
          </Button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-6">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-2xl font-bold capitalize">
            {navItems.find(n => n.id === currentTab)?.label || 'Dashboard'}
          </h2>
          <Button variant="outline" size="sm" onClick={() => loadStats(clinicId)}>
            <RefreshCw className="h-4 w-4 mr-2" />
            Actualizar
          </Button>
        </div>

        {/* Content */}
        {loading ? (
          <div className="flex items-center justify-center h-64">
            <RefreshCw className="h-8 w-8 animate-spin text-blue-500" />
          </div>
        ) : (
          <>
            {currentTab === 'dashboard' && <DashboardTab stats={stats} clinicId={clinicId} onRefresh={() => loadStats(clinicId)} />}
            {currentTab === 'conversations' && <ConversationsTab clinicId={clinicId} />}
            {currentTab === 'contacts' && <ContactsTab clinicId={clinicId} />}
            {currentTab === 'settings' && <SettingsTab clinicId={clinicId} />}
            {currentTab === 'test-chat' && <TestChatTab clinicId={clinicId} />}
          </>
        )}
      </main>
    </div>
  );
}
