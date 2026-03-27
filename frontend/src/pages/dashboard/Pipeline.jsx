import React, { useState, useEffect } from 'react';
import DashboardLayout from '../../components/DashboardLayout';
import { Card } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { useTheme } from '../../context/ThemeContext';
import {
  Users,
  Phone,
  MessageSquare,
  Calendar,
  Loader2,
  RefreshCw,
  Flame,
  Mail,
  Clock,
  CheckCircle,
  XCircle,
  ArrowRight,
  Lock
} from 'lucide-react';

const API_URL = process.env.REACT_APP_BACKEND_URL;

const PIPELINE_STAGES = [
  { id: 'new', label: 'Nuevo', color: 'blue', icon: Users },
  { id: 'contacted', label: 'Contactado', color: 'yellow', icon: MessageSquare },
  { id: 'follow_up_1', label: 'Follow-up 1', color: 'orange', icon: Clock },
  { id: 'follow_up_2', label: 'Follow-up 2', color: 'purple', icon: ArrowRight },
  { id: 'responded', label: 'Respondió', color: 'green', icon: CheckCircle },
  { id: 'no_response', label: 'Sin Respuesta', color: 'gray', icon: XCircle }
];

export default function Pipeline() {
  const [leads, setLeads] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const { theme } = useTheme();

  const cardBg = theme === 'dark' ? 'bg-slate-800/50 border-slate-700' : 'bg-white border-gray-200';
  const textPrimary = theme === 'dark' ? 'text-white' : 'text-gray-900';
  const textSecondary = theme === 'dark' ? 'text-gray-300' : 'text-gray-600';
  const textMuted = theme === 'dark' ? 'text-gray-400' : 'text-gray-500';

  useEffect(() => {
    loadLeads();
    // Auto-refresh every 60 seconds
    const interval = setInterval(() => loadLeads(true), 60000);
    return () => clearInterval(interval);
  }, []);

  const loadLeads = async (showRefresh = false) => {
    if (showRefresh) setRefreshing(true);
    else setLoading(true);

    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');

      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/follow-ups?limit=200`, {
        headers: { Authorization: `Bearer ${token}` }
      });

      if (res.ok) {
        const data = await res.json();
        setLeads(data.leads || []);
      }
    } catch (err) {
      console.error('Error loading leads:', err);
    }
    setLoading(false);
    setRefreshing(false);
  };

  const getLeadsByStage = (stageId) => {
    return leads.filter(lead => lead.status === stageId);
  };

  const getStageColor = (color) => {
    const colors = {
      blue: { bg: 'bg-blue-500/20', border: 'border-blue-500', text: 'text-blue-400', header: 'bg-blue-500/10' },
      yellow: { bg: 'bg-yellow-500/20', border: 'border-yellow-500', text: 'text-yellow-400', header: 'bg-yellow-500/10' },
      orange: { bg: 'bg-orange-500/20', border: 'border-orange-500', text: 'text-orange-400', header: 'bg-orange-500/10' },
      purple: { bg: 'bg-purple-500/20', border: 'border-purple-500', text: 'text-purple-400', header: 'bg-purple-500/10' },
      green: { bg: 'bg-green-500/20', border: 'border-green-500', text: 'text-green-400', header: 'bg-green-500/10' },
      gray: { bg: 'bg-gray-500/20', border: 'border-gray-500', text: 'text-gray-400', header: 'bg-gray-500/10' }
    };
    return colors[color] || colors.gray;
  };

  const formatTimeAgo = (dateStr) => {
    if (!dateStr) return '';
    const date = new Date(dateStr);
    const now = new Date();
    const diffMs = now - date;
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 60) return `${diffMins}m`;
    if (diffHours < 24) return `${diffHours}h`;
    return `${diffDays}d`;
  };

  const openWhatsApp = (phone) => {
    const cleanPhone = phone.replace(/\D/g, '');
    window.open(`https://wa.me/${cleanPhone.startsWith('52') ? cleanPhone : '52' + cleanPhone}`, '_blank');
  };

  // Get message status for display
  const getMessageStatus = (lead) => {
    if (lead.day7_sent_at) return { text: 'Day 7 ✅', color: 'text-purple-400' };
    if (lead.day3_sent_at) return { text: 'Day 3 ✅', color: 'text-orange-400' };
    if (lead.day0_reminder_sent_at) return { text: '+24h ✅', color: 'text-yellow-400' };
    if (lead.day0_sent_at) return { text: 'Day 0 ✅', color: 'text-green-400' };
    return { text: 'Pendiente', color: 'text-gray-400' };
  };

  if (loading) {
    return (
      <DashboardLayout>
        <div className="flex items-center justify-center h-96">
          <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
        </div>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout>
      <div className="space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className={`text-2xl font-bold ${textPrimary}`}>Pipeline de Ventas</h1>
            <p className={textSecondary}>
              <Lock className="w-4 h-4 inline mr-1" />
              Vista de solo lectura • {leads.length} leads totales • Auto-refresh cada 60s
            </p>
          </div>
          <Button
            variant="outline"
            onClick={() => loadLeads(true)}
            disabled={refreshing}
            className={theme === 'dark' ? 'border-slate-600' : ''}
          >
            {refreshing ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
          </Button>
        </div>

        {/* Info Banner */}
        <div className={`p-3 rounded-lg ${theme === 'dark' ? 'bg-blue-500/10 border border-blue-500/30' : 'bg-blue-50 border border-blue-200'}`}>
          <p className={`text-sm ${theme === 'dark' ? 'text-blue-300' : 'text-blue-700'}`}>
            <Lock className="w-4 h-4 inline mr-2" />
            El pipeline muestra el estado actual de los leads. Los movimientos entre etapas son automáticos según los mensajes enviados y respuestas recibidas.
          </p>
        </div>

        {/* Pipeline Board - READ ONLY */}
        <div className="flex gap-4 overflow-x-auto pb-4" style={{ minHeight: '70vh' }}>
          {PIPELINE_STAGES.map((stage) => {
            const stageLeads = getLeadsByStage(stage.id);
            const colors = getStageColor(stage.color);
            const StageIcon = stage.icon;

            return (
              <div
                key={stage.id}
                className={`flex-shrink-0 w-72 rounded-xl border-2 ${
                  theme === 'dark' ? 'border-slate-700 bg-slate-800/30' : 'border-gray-200 bg-gray-50'
                }`}
              >
                {/* Stage Header */}
                <div className={`p-3 rounded-t-xl ${colors.header} border-b ${theme === 'dark' ? 'border-slate-700' : 'border-gray-200'}`}>
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <StageIcon className={`w-4 h-4 ${colors.text}`} />
                      <span className={`font-semibold ${textPrimary}`}>{stage.label}</span>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${colors.bg} ${colors.text}`}>
                      {stageLeads.length}
                    </span>
                  </div>
                </div>

                {/* Stage Content - NO DRAG */}
                <div className="p-2 space-y-2 min-h-96 max-h-[60vh] overflow-y-auto">
                  {stageLeads.length === 0 ? (
                    <div className={`text-center py-8 ${textMuted}`}>
                      <p className="text-sm">Sin leads</p>
                    </div>
                  ) : (
                    stageLeads.map((lead) => {
                      const msgStatus = getMessageStatus(lead);
                      return (
                        <div
                          key={lead.id}
                          className={`p-3 rounded-lg ${cardBg} border ${theme === 'dark' ? 'border-slate-600' : 'border-gray-200'}`}
                        >
                          <div className="flex items-start gap-2">
                            <div className="flex-1 min-w-0">
                              {/* Lead Name & Score */}
                              <div className="flex items-center gap-2 mb-1">
                                <span className={`font-medium truncate ${textPrimary}`}>{lead.lead_name}</span>
                                {lead.is_hot_lead && <Flame className="w-4 h-4 text-orange-500 flex-shrink-0" />}
                                {lead.lead_score && (
                                  <span className={`text-xs px-1.5 py-0.5 rounded ${
                                    lead.lead_score >= 80 ? 'bg-green-500/20 text-green-400' :
                                    lead.lead_score >= 60 ? 'bg-yellow-500/20 text-yellow-400' :
                                    'bg-gray-500/20 text-gray-400'
                                  }`}>
                                    {lead.lead_score}
                                  </span>
                                )}
                              </div>

                              {/* Phone */}
                              <div className={`flex items-center gap-1 text-xs ${textMuted} mb-1`}>
                                <Phone className="w-3 h-3" />
                                <span className="truncate">{lead.lead_phone}</span>
                              </div>

                              {/* Message Status & Time */}
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className={`text-xs px-1.5 py-0.5 rounded bg-slate-700/50 ${msgStatus.color}`}>
                                  {msgStatus.text}
                                </span>
                                {lead.interested_service && (
                                  <span className="text-xs px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-400">
                                    {lead.interested_service}
                                  </span>
                                )}
                                {lead.lead_email && (
                                  <Mail className="w-3 h-3 text-blue-400" />
                                )}
                                <span className={`text-xs ${textMuted}`}>
                                  {formatTimeAgo(lead.created_at)}
                                </span>
                              </div>

                              {/* Quick Actions */}
                              <div className="flex gap-1 mt-2">
                                <button
                                  onClick={() => openWhatsApp(lead.lead_phone)}
                                  className="p-1.5 rounded bg-green-500/20 text-green-400 hover:bg-green-500/30 transition-colors"
                                  title="Abrir WhatsApp"
                                >
                                  <MessageSquare className="w-3 h-3" />
                                </button>
                              </div>
                            </div>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {/* Legend */}
        <div className={`flex items-center justify-center gap-6 py-3 ${textMuted} text-xs`}>
          <span className="flex items-center gap-1">
            <Flame className="w-4 h-4 text-orange-500" /> Hot Lead (60+ pts)
          </span>
          <span className="flex items-center gap-1">
            <Mail className="w-4 h-4 text-blue-400" /> Tiene email
          </span>
          <span className="flex items-center gap-1">
            <Lock className="w-4 h-4" /> Solo lectura
          </span>
        </div>
      </div>
    </DashboardLayout>
  );
}
