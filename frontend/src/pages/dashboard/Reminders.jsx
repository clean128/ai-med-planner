import React, { useState, useEffect } from 'react';
import DashboardLayout from '../../components/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Textarea } from '../../components/ui/textarea';
import { Switch } from '../../components/ui/switch';
import { useTheme } from '../../context/ThemeContext';
import {
  Bell,
  Clock,
  MessageSquare,
  Mail,
  Save,
  Loader2,
  CheckCircle,
  AlertCircle,
  Send,
  History,
  Trash2,
  RefreshCw
} from 'lucide-react';

const API_URL = process.env.REACT_APP_BACKEND_URL;

export default function Reminders() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [sendingTest, setSendingTest] = useState(false);
  const [message, setMessage] = useState({ type: '', text: '' });
  const [settings, setSettings] = useState({
    enabled: true,
    hours_before: 24,
    send_whatsapp: true,
    send_email: true,
    custom_message: ''
  });
  const [logs, setLogs] = useState([]);
  const [scheduledReminders, setScheduledReminders] = useState([]);
  const [deletingReminder, setDeletingReminder] = useState(null);
  const [cleaningDuplicates, setCleaningDuplicates] = useState(false);
  const { theme } = useTheme();

  const cardBg = theme === 'dark' ? 'bg-slate-800/50 border-slate-700' : 'bg-white border-gray-200 shadow-sm';
  const inputBg = theme === 'dark' ? 'bg-slate-700/50 border-slate-600 text-white' : 'bg-white border-gray-300 text-gray-900';
  const textPrimary = theme === 'dark' ? 'text-white' : 'text-gray-900';
  const textSecondary = theme === 'dark' ? 'text-gray-400' : 'text-gray-600';
  const textMuted = theme === 'dark' ? 'text-gray-500' : 'text-gray-500';
  const channelBg = theme === 'dark' ? 'bg-slate-700/30' : 'bg-gray-50';

  useEffect(() => {
    loadSettings();
    loadLogs();
    loadScheduledReminders();
  }, []);

  const loadSettings = async () => {
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/reminder-settings`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (res.ok) {
        const data = await res.json();
        setSettings({
          enabled: data.enabled ?? true,
          hours_before: data.hours_before ?? 24,
          send_whatsapp: data.send_whatsapp ?? true,
          send_email: data.send_email ?? true,
          custom_message: data.custom_message || ''
        });
      }
    } catch (err) {
      console.error('Error loading settings:', err);
    }
    setLoading(false);
  };

  const loadLogs = async () => {
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/reminders-log?limit=20`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (res.ok) {
        const data = await res.json();
        setLogs(data);
      }
    } catch (err) {
      console.error('Error loading logs:', err);
    }
  };

  const loadScheduledReminders = async () => {
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/scheduled-reminders`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (res.ok) {
        const data = await res.json();
        // Handle both array response and object with reminders property
        const reminders = Array.isArray(data) ? data : (data.reminders || []);
        setScheduledReminders(reminders);
      }
    } catch (err) {
      console.error('Error loading scheduled reminders:', err);
    }
  };

  const saveSettings = async () => {
    setSaving(true);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/reminder-settings`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify(settings)
      });
      
      if (res.ok) {
        setMessage({ type: 'success', text: '¡Configuración guardada!' });
        setTimeout(() => setMessage({ type: '', text: '' }), 3000);
      }
    } catch (err) {
      setMessage({ type: 'error', text: 'Error al guardar' });
    }
    setSaving(false);
  };

  const sendTestReminders = async () => {
    setSendingTest(true);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/send-reminders`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (res.ok) {
        const data = await res.json();
        setMessage({ 
          type: 'success', 
          text: `✅ ${data.reminders_sent} recordatorios enviados` 
        });
        loadLogs();
        setTimeout(() => setMessage({ type: '', text: '' }), 5000);
      }
    } catch (err) {
      setMessage({ type: 'error', text: 'Error al enviar recordatorios' });
    }
    setSendingTest(false);
  };

  const deleteReminder = async (reminderId) => {
    if (!window.confirm('¿Eliminar este recordatorio?')) return;
    
    setDeletingReminder(reminderId);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/scheduled-reminders/${reminderId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (res.ok) {
        setMessage({ type: 'success', text: '✅ Recordatorio eliminado' });
        loadScheduledReminders();
        setTimeout(() => setMessage({ type: '', text: '' }), 3000);
      } else {
        setMessage({ type: 'error', text: 'Error al eliminar recordatorio' });
      }
    } catch (err) {
      setMessage({ type: 'error', text: 'Error al eliminar recordatorio' });
    }
    setDeletingReminder(null);
  };

  const cleanupDuplicates = async () => {
    if (!window.confirm('¿Limpiar recordatorios duplicados?')) return;
    
    setCleaningDuplicates(true);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/scheduled-reminders/cleanup-duplicates`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (res.ok) {
        const data = await res.json();
        setMessage({ 
          type: 'success', 
          text: `✅ ${data.duplicates_deleted} duplicados eliminados` 
        });
        loadScheduledReminders();
        setTimeout(() => setMessage({ type: '', text: '' }), 5000);
      } else {
        setMessage({ type: 'error', text: 'Error al limpiar duplicados' });
      }
    } catch (err) {
      setMessage({ type: 'error', text: 'Error al limpiar duplicados' });
    }
    setCleaningDuplicates(false);
  };

  const formatReminderType = (type) => {
    const types = {
      'reminder_24h': '24 horas antes',
      'reminder_2h': '2 horas antes',
      '24h': '24 horas antes',
      '2h': '2 horas antes'
    };
    return types[type] || type;
  };

  if (loading) {
    return (
      <DashboardLayout>
        <div className="flex items-center justify-center h-64">
          <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
        </div>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className={`text-2xl font-bold flex items-center gap-2 ${textPrimary}`}>
              <Bell className="w-7 h-7 text-yellow-500" />
              Recordatorios Automáticos
            </h1>
            <p className={`${textSecondary} mt-1`}>
              Configura recordatorios de citas para tus pacientes
            </p>
          </div>
          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={sendTestReminders}
              disabled={sendingTest}
              className={theme === 'dark' ? 'border-slate-600' : 'border-gray-300'}
            >
              {sendingTest ? (
                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
              ) : (
                <Send className="w-4 h-4 mr-2" />
              )}
              Enviar Ahora
            </Button>
            <Button
              onClick={saveSettings}
              disabled={saving}
              className="bg-gradient-to-r from-blue-600 to-cyan-600 text-white"
            >
              {saving ? (
                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
              ) : (
                <Save className="w-4 h-4 mr-2" />
              )}
              Guardar
            </Button>
          </div>
        </div>

        {/* Message */}
        {message.text && (
          <div className={`p-4 rounded-lg flex items-center gap-2 ${
            message.type === 'success' ? 'bg-green-500/20 text-green-600' : 'bg-red-500/20 text-red-600'
          }`}>
            {message.type === 'success' ? <CheckCircle className="w-5 h-5" /> : <AlertCircle className="w-5 h-5" />}
            {message.text}
          </div>
        )}

        <div className="grid md:grid-cols-2 gap-6">
          {/* Settings */}
          <Card className={cardBg}>
            <CardHeader>
              <CardTitle className={`text-lg ${textPrimary}`}>Configuración</CardTitle>
              <CardDescription className={textSecondary}>Define cuándo y cómo enviar recordatorios</CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              {/* Enable/Disable */}
              <div className="flex items-center justify-between">
                <div>
                  <p className={`font-medium ${textPrimary}`}>Recordatorios activos</p>
                  <p className={`text-sm ${textMuted}`}>Enviar recordatorios automáticamente</p>
                </div>
                <Switch
                  checked={settings.enabled}
                  onCheckedChange={(checked) => setSettings({ ...settings, enabled: checked })}
                />
              </div>

              {/* Hours before */}
              <div>
                <label className={`text-sm ${textSecondary} mb-2 block flex items-center gap-2`}>
                  <Clock className="w-4 h-4" />
                  Horas antes de la cita
                </label>
                <Input
                  type="number"
                  value={settings.hours_before}
                  onChange={(e) => setSettings({ ...settings, hours_before: parseInt(e.target.value) || 24 })}
                  min={1}
                  max={72}
                  className={`${inputBg} w-32`}
                />
              </div>

              {/* Channels */}
              <div className="space-y-4">
                <p className={`text-sm ${textSecondary}`}>Canales de envío</p>
                
                <div className={`flex items-center justify-between p-3 ${channelBg} rounded-lg`}>
                  <div className="flex items-center gap-3">
                    <MessageSquare className="w-5 h-5 text-green-500" />
                    <div>
                      <p className={`font-medium ${textPrimary}`}>WhatsApp</p>
                      <p className={`text-xs ${textMuted}`}>Vía Meta Business API</p>
                    </div>
                  </div>
                  <Switch
                    checked={settings.send_whatsapp}
                    onCheckedChange={(checked) => setSettings({ ...settings, send_whatsapp: checked })}
                  />
                </div>

                <div className={`flex items-center justify-between p-3 ${channelBg} rounded-lg`}>
                  <div className="flex items-center gap-3">
                    <Mail className="w-5 h-5 text-blue-500" />
                    <div>
                      <p className={`font-medium ${textPrimary}`}>Email</p>
                      <p className={`text-xs ${textMuted}`}>Vía Resend</p>
                    </div>
                  </div>
                  <Switch
                    checked={settings.send_email}
                    onCheckedChange={(checked) => setSettings({ ...settings, send_email: checked })}
                  />
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Custom Message */}
          <Card className={cardBg}>
            <CardHeader>
              <CardTitle className={`text-lg ${textPrimary}`}>Mensaje Personalizado</CardTitle>
              <CardDescription className={textSecondary}>
                Personaliza el mensaje de recordatorio (opcional)
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Textarea
                value={settings.custom_message}
                onChange={(e) => setSettings({ ...settings, custom_message: e.target.value })}
                placeholder={`Ejemplo:
🏥 Recordatorio de cita

Hola {nombre}, te recordamos tu cita para {servicio}.

📅 {fecha}

¿Necesitas reagendar? Responde a este mensaje.`}
                className={`${inputBg} min-h-[200px]`}
              />
              <p className={`text-xs ${textMuted} mt-2`}>
                Variables disponibles: {'{nombre}'}, {'{fecha}'}, {'{servicio}'}
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Scheduled Reminders */}
        <Card className={cardBg}>
          <CardHeader>
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className={`text-lg flex items-center gap-2 ${textPrimary}`}>
                  <Clock className="w-5 h-5 text-yellow-500" />
                  Recordatorios Programados ({scheduledReminders.length})
                </CardTitle>
                <CardDescription className={textSecondary}>
                  Próximos recordatorios por enviar
                </CardDescription>
              </div>
              {scheduledReminders.length > 0 && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={cleanupDuplicates}
                  disabled={cleaningDuplicates}
                  className={theme === 'dark' ? 'border-slate-600' : 'border-gray-300'}
                >
                  {cleaningDuplicates ? (
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  ) : (
                    <RefreshCw className="w-4 h-4 mr-2" />
                  )}
                  Limpiar Duplicados
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {scheduledReminders.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className={`text-left ${textSecondary} text-sm border-b ${theme === 'dark' ? 'border-slate-700' : 'border-gray-200'}`}>
                      <th className="pb-3">Paciente</th>
                      <th className="pb-3">Cita</th>
                      <th className="pb-3">Tipo</th>
                      <th className="pb-3">Envío programado</th>
                      <th className="pb-3">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className={`divide-y ${theme === 'dark' ? 'divide-slate-700' : 'divide-gray-200'}`}>
                    {scheduledReminders.map((r, idx) => (
                      <tr key={idx} className="text-sm">
                        <td className={`py-3 ${textPrimary}`}>
                          <div>
                            <p className="font-medium">{r.patient_name}</p>
                            <p className={`text-xs ${textMuted}`}>{r.patient_phone}</p>
                          </div>
                        </td>
                        <td className={`py-3 ${textSecondary}`}>
                          {r.appointment_date ? new Date(r.appointment_date).toLocaleString('es-MX', {
                            weekday: 'short',
                            day: '2-digit',
                            month: 'short',
                            hour: '2-digit',
                            minute: '2-digit'
                          }) : 'N/A'}
                        </td>
                        <td className="py-3">
                          <span className={`px-2 py-1 rounded-full text-xs ${
                            r.reminder_type?.includes('24') 
                              ? 'bg-blue-500/20 text-blue-500' 
                              : 'bg-orange-500/20 text-orange-500'
                          }`}>
                            {formatReminderType(r.reminder_type)}
                          </span>
                        </td>
                        <td className={`py-3 ${textSecondary}`}>
                          {r.scheduled_for ? new Date(r.scheduled_for).toLocaleString('es-MX', {
                            weekday: 'short',
                            day: '2-digit',
                            month: 'short',
                            hour: '2-digit',
                            minute: '2-digit'
                          }) : 'N/A'}
                        </td>
                        <td className="py-3">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => deleteReminder(r.id)}
                            disabled={deletingReminder === r.id}
                            className="text-red-500 hover:text-red-600 hover:bg-red-500/10"
                          >
                            {deletingReminder === r.id ? (
                              <Loader2 className="w-4 h-4 animate-spin" />
                            ) : (
                              <Trash2 className="w-4 h-4" />
                            )}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className={`${textMuted} text-center py-8`}>
                No hay recordatorios programados
              </p>
            )}
          </CardContent>
        </Card>

        {/* Logs */}
        <Card className={cardBg}>
          <CardHeader>
            <CardTitle className={`text-lg flex items-center gap-2 ${textPrimary}`}>
              <History className="w-5 h-5 text-purple-500" />
              Historial de Recordatorios
            </CardTitle>
          </CardHeader>
          <CardContent>
            {logs.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className={`text-left ${textSecondary} text-sm border-b ${theme === 'dark' ? 'border-slate-700' : 'border-gray-200'}`}>
                      <th className="pb-3">Fecha</th>
                      <th className="pb-3">Paciente</th>
                      <th className="pb-3">WhatsApp</th>
                      <th className="pb-3">Email</th>
                    </tr>
                  </thead>
                  <tbody className={`divide-y ${theme === 'dark' ? 'divide-slate-700' : 'divide-gray-200'}`}>
                    {logs.map((log, idx) => (
                      <tr key={idx} className="text-sm">
                        <td className={`py-3 ${textSecondary}`}>
                          {new Date(log.sent_at).toLocaleString('es-MX', {
                            day: '2-digit',
                            month: 'short',
                            hour: '2-digit',
                            minute: '2-digit'
                          })}
                        </td>
                        <td className={`py-3 ${textPrimary}`}>
                          {log.patient_phone || log.patient_email || 'N/A'}
                        </td>
                        <td className="py-3">
                          {log.whatsapp_sent ? (
                            <span className="text-green-500">✓ Enviado</span>
                          ) : (
                            <span className={textMuted}>-</span>
                          )}
                        </td>
                        <td className="py-3">
                          {log.email_sent ? (
                            <span className="text-blue-500">✓ Enviado</span>
                          ) : (
                            <span className={textMuted}>-</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className={`${textMuted} text-center py-8`}>
                No hay recordatorios enviados aún
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
}
