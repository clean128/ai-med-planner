import React, { useState, useEffect } from 'react';
import DashboardLayout from '../../components/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle } from '../../components/ui/card';
import { useTheme } from '../../context/ThemeContext';
import {
  TrendingUp,
  Users,
  Clock,
  CheckCircle,
  XCircle,
  MessageSquare,
  BarChart3,
  ArrowUp,
  ArrowDown,
  Loader2,
  Target,
  Zap
} from 'lucide-react';

const API = process.env.REACT_APP_BACKEND_URL;

const FollowUpAnalytics = () => {
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);
  const { theme } = useTheme();

  const cardBg = theme === 'dark' ? 'bg-slate-800/50 border-slate-700' : 'bg-white border-gray-200 shadow-sm';
  const textPrimary = theme === 'dark' ? 'text-white' : 'text-gray-900';
  const textSecondary = theme === 'dark' ? 'text-gray-400' : 'text-gray-600';
  const textMuted = theme === 'dark' ? 'text-gray-500' : 'text-gray-500';

  useEffect(() => {
    loadAnalytics();
  }, []);

  const loadAnalytics = async () => {
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const response = await fetch(`${API}/api/clinic/${clinicId}/follow-ups/analytics`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (response.ok) {
        setAnalytics(await response.json());
      }
    } catch (error) {
      console.error('Error loading analytics:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <DashboardLayout title="Analytics de Follow-ups">
        <div className="flex items-center justify-center h-64">
          <Loader2 className="w-8 h-8 text-blue-500 animate-spin" />
        </div>
      </DashboardLayout>
    );
  }

  if (!analytics) {
    return (
      <DashboardLayout title="Analytics de Follow-ups">
        <div className="text-center py-12">
          <BarChart3 className={`w-12 h-12 mx-auto mb-4 ${textMuted}`} />
          <p className={textSecondary}>No hay datos disponibles</p>
        </div>
      </DashboardLayout>
    );
  }

  const { funnel, conversion_rate, avg_response_time_hours, response_rate, by_source, last_7_days, daily_breakdown } = analytics;

  return (
    <DashboardLayout title="Analytics de Follow-ups">
      <div className="space-y-6">
        {/* Header Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card className={`${cardBg} border-l-4 border-l-blue-500`}>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className={`text-sm ${textMuted}`}>Total Leads</p>
                  <p className={`text-2xl font-bold ${textPrimary}`}>{funnel.total_leads}</p>
                </div>
                <Users className="w-8 h-8 text-blue-500 opacity-50" />
              </div>
            </CardContent>
          </Card>

          <Card className={`${cardBg} border-l-4 border-l-green-500`}>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className={`text-sm ${textMuted}`}>Conversiones</p>
                  <p className={`text-2xl font-bold ${textPrimary}`}>{funnel.converted}</p>
                </div>
                <CheckCircle className="w-8 h-8 text-green-500 opacity-50" />
              </div>
            </CardContent>
          </Card>

          <Card className={`${cardBg} border-l-4 border-l-purple-500`}>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className={`text-sm ${textMuted}`}>Tasa Conversión</p>
                  <p className={`text-2xl font-bold ${textPrimary}`}>{conversion_rate}%</p>
                </div>
                <Target className="w-8 h-8 text-purple-500 opacity-50" />
              </div>
            </CardContent>
          </Card>

          <Card className={`${cardBg} border-l-4 border-l-orange-500`}>
            <CardContent className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className={`text-sm ${textMuted}`}>Tiempo Respuesta</p>
                  <p className={`text-2xl font-bold ${textPrimary}`}>{avg_response_time_hours}h</p>
                </div>
                <Clock className="w-8 h-8 text-orange-500 opacity-50" />
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Funnel Visualization */}
        <Card className={cardBg}>
          <CardHeader>
            <CardTitle className={`flex items-center gap-2 ${textPrimary}`}>
              <TrendingUp className="w-5 h-5 text-blue-500" />
              Embudo de Conversión
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              <FunnelStep 
                label="Day 0 - Contactados" 
                value={funnel.contacted_day0} 
                total={funnel.total_leads}
                color="bg-blue-500"
                theme={theme}
              />
              <FunnelStep 
                label="+24h - Recordatorio" 
                value={funnel.received_reminder_24h} 
                total={funnel.total_leads}
                color="bg-cyan-500"
                theme={theme}
              />
              <FunnelStep 
                label="Day 3 - Seguimiento" 
                value={funnel.received_day3} 
                total={funnel.total_leads}
                color="bg-purple-500"
                theme={theme}
              />
              <FunnelStep 
                label="Day 7 - Final" 
                value={funnel.received_day7} 
                total={funnel.total_leads}
                color="bg-orange-500"
                theme={theme}
              />
              <FunnelStep 
                label="Convertidos (Cita)" 
                value={funnel.converted} 
                total={funnel.total_leads}
                color="bg-green-500"
                theme={theme}
              />
            </div>
            
            <div className="mt-6 pt-4 border-t border-gray-200 dark:border-slate-700 flex justify-between text-sm">
              <div className={textMuted}>
                <span className="text-yellow-500">●</span> En proceso: {funnel.in_progress}
              </div>
              <div className={textMuted}>
                <span className="text-red-500">●</span> Opt-out: {funnel.opted_out}
              </div>
              <div className={textMuted}>
                <span className="text-green-500">●</span> Respondieron: {response_rate}%
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="grid md:grid-cols-2 gap-6">
          {/* Last 7 Days */}
          <Card className={cardBg}>
            <CardHeader>
              <CardTitle className={`flex items-center gap-2 ${textPrimary}`}>
                <Zap className="w-5 h-5 text-yellow-500" />
                Últimos 7 días
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <div className="flex justify-between items-center">
                  <span className={textSecondary}>Nuevos leads</span>
                  <span className={`text-xl font-bold ${textPrimary}`}>{last_7_days.new_leads}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className={textSecondary}>Conversiones</span>
                  <span className={`text-xl font-bold text-green-500`}>{last_7_days.conversions}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className={textSecondary}>Tasa conversión</span>
                  <span className={`text-xl font-bold ${last_7_days.conversion_rate > conversion_rate ? 'text-green-500' : 'text-orange-500'}`}>
                    {last_7_days.conversion_rate}%
                    {last_7_days.conversion_rate > conversion_rate ? (
                      <ArrowUp className="w-4 h-4 inline ml-1" />
                    ) : (
                      <ArrowDown className="w-4 h-4 inline ml-1" />
                    )}
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* By Source */}
          <Card className={cardBg}>
            <CardHeader>
              <CardTitle className={`flex items-center gap-2 ${textPrimary}`}>
                <BarChart3 className="w-5 h-5 text-purple-500" />
                Por Fuente
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {by_source.map((source, idx) => (
                  <div key={idx} className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className={`text-sm ${textSecondary}`}>
                        {source.source === 'facebook_form' ? '📘 Facebook Form' :
                         source.source === 'facebook_dm' ? '💬 Facebook DM' :
                         source.source === 'instagram_dm' ? '📷 Instagram DM' :
                         source.source === 'whatsapp' ? '💚 WhatsApp' :
                         source.source === 'direct_booking' ? '📅 Directo' :
                         source.source}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className={`text-sm font-medium ${textPrimary}`}>{source.total}</span>
                      <span className={`text-xs ml-2 ${source.conversion_rate > 5 ? 'text-green-500' : textMuted}`}>
                        ({source.conversion_rate}%)
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Daily Chart */}
        <Card className={cardBg}>
          <CardHeader>
            <CardTitle className={`flex items-center gap-2 ${textPrimary}`}>
              <BarChart3 className="w-5 h-5 text-blue-500" />
              Leads por Día (últimos 14 días)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-end gap-1 h-32">
              {daily_breakdown.map((day, idx) => {
                const maxLeads = Math.max(...daily_breakdown.map(d => d.leads), 1);
                const height = (day.leads / maxLeads) * 100;
                return (
                  <div key={idx} className="flex-1 flex flex-col items-center">
                    <div 
                      className="w-full bg-blue-500 rounded-t relative group"
                      style={{ height: `${height}%`, minHeight: day.leads > 0 ? '4px' : '0' }}
                    >
                      {day.conversions > 0 && (
                        <div 
                          className="absolute bottom-0 left-0 right-0 bg-green-500 rounded-t"
                          style={{ height: `${(day.conversions / day.leads) * 100}%` }}
                        />
                      )}
                      <div className="absolute -top-8 left-1/2 -translate-x-1/2 bg-gray-900 text-white text-xs px-2 py-1 rounded opacity-0 group-hover:opacity-100 whitespace-nowrap z-10">
                        {day.leads} leads, {day.conversions} conv.
                      </div>
                    </div>
                    <span className={`text-xs mt-1 ${textMuted}`}>
                      {new Date(day.date).toLocaleDateString('es-MX', { day: '2-digit' })}
                    </span>
                  </div>
                );
              })}
            </div>
            <div className="flex justify-center gap-6 mt-4 text-xs">
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 bg-blue-500 rounded" />
                <span className={textMuted}>Leads</span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 bg-green-500 rounded" />
                <span className={textMuted}>Conversiones</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
};

const FunnelStep = ({ label, value, total, color, theme }) => {
  const percentage = total > 0 ? (value / total) * 100 : 0;
  const textPrimary = theme === 'dark' ? 'text-white' : 'text-gray-900';
  const textMuted = theme === 'dark' ? 'text-gray-500' : 'text-gray-500';
  
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-sm">
        <span className={textPrimary}>{label}</span>
        <span className={textMuted}>{value} ({percentage.toFixed(0)}%)</span>
      </div>
      <div className={`h-3 rounded-full ${theme === 'dark' ? 'bg-slate-700' : 'bg-gray-200'}`}>
        <div 
          className={`h-full ${color} rounded-full transition-all duration-500`}
          style={{ width: `${percentage}%` }}
        />
      </div>
    </div>
  );
};

export default FollowUpAnalytics;
