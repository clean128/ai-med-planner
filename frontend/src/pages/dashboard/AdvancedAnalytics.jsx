import React, { useState, useEffect, useCallback } from 'react';
import DashboardLayout from '../../components/DashboardLayout';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { useTheme } from '../../context/ThemeContext';
import { 
  BarChart3, TrendingUp, TrendingDown, MessageSquare, 
  Users, Calendar, AlertTriangle, HelpCircle, Clock,
  ArrowRight, Loader2
} from 'lucide-react';

const API_URL = process.env.REACT_APP_BACKEND_URL;

export default function AdvancedAnalytics() {
  const { theme } = useTheme();
  const [loading, setLoading] = useState(true);
  const [conversationData, setConversationData] = useState(null);
  const [funnelData, setFunnelData] = useState(null);
  const [period, setPeriod] = useState(30);

  // Theme classes
  const cardBg = theme === 'dark' ? 'bg-slate-800/50 border-slate-700' : 'bg-white border-gray-200 shadow-sm';
  const textPrimary = theme === 'dark' ? 'text-white' : 'text-gray-900';
  const textSecondary = theme === 'dark' ? 'text-gray-400' : 'text-gray-600';

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const token = localStorage.getItem('token');
      const clinicId = localStorage.getItem('clinicId');
      
      const [convRes, funnelRes] = await Promise.all([
        fetch(`${API_URL}/api/clinic/${clinicId}/analytics/conversations?days=${period}`, {
          headers: { Authorization: `Bearer ${token}` }
        }),
        fetch(`${API_URL}/api/clinic/${clinicId}/analytics/funnel?days=${period}`, {
          headers: { Authorization: `Bearer ${token}` }
        })
      ]);
      
      if (convRes.ok) setConversationData(await convRes.json());
      if (funnelRes.ok) setFunnelData(await funnelRes.json());
    } catch (err) {
      console.error('Error loading analytics:', err);
    }
    setLoading(false);
  }, [period]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const questionLabels = {
    precio: { label: '💰 Precios', color: 'bg-green-500' },
    horarios: { label: '🕐 Horarios', color: 'bg-blue-500' },
    ubicacion: { label: '📍 Ubicación', color: 'bg-purple-500' },
    procedimiento: { label: '💉 Procedimientos', color: 'bg-orange-500' },
    cita: { label: '📅 Citas', color: 'bg-cyan-500' },
    financiamiento: { label: '💳 Pagos/MSI', color: 'bg-pink-500' }
  };

  const objectionLabels = {
    precio_alto: { label: '💸 Precio alto', color: 'bg-red-500' },
    miedo: { label: '😰 Miedo', color: 'bg-yellow-500' },
    tiempo: { label: '⏰ No tiene tiempo', color: 'bg-gray-500' },
    consultar: { label: '👥 Quiere consultar', color: 'bg-indigo-500' },
    otra_opcion: { label: '🔍 Busca opciones', color: 'bg-teal-500' }
  };

  if (loading) {
    return (
      <DashboardLayout title="Analytics Avanzados">
        <div className="flex items-center justify-center h-64">
          <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
        </div>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout title="Analytics Avanzados">
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className={`text-2xl font-bold flex items-center gap-2 ${textPrimary}`}>
              <BarChart3 className="w-7 h-7 text-blue-500" />
              Analytics Avanzados
            </h1>
            <p className={textSecondary}>
              Insights de conversaciones, objeciones y embudo de conversión
            </p>
          </div>
          <div className="flex gap-2">
            {[7, 30, 90].map(d => (
              <Button
                key={d}
                variant={period === d ? "default" : "outline"}
                size="sm"
                onClick={() => setPeriod(d)}
              >
                {d} días
              </Button>
            ))}
          </div>
        </div>

        {/* Funnel */}
        {funnelData && (
          <Card className={cardBg}>
            <CardHeader>
              <CardTitle className={`flex items-center gap-2 ${textPrimary}`}>
                <TrendingUp className="w-5 h-5 text-green-400" />
                Embudo de Conversión
              </CardTitle>
              <CardDescription className={textSecondary}>
                De contacto inicial a cita completada
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                {funnelData.funnel?.map((stage, idx) => (
                  <div key={stage.stage} className="relative">
                    <div className="flex items-center justify-between mb-1">
                      <span className={`text-sm font-medium ${textPrimary}`}>{stage.stage}</span>
                      <span className={`text-sm ${textSecondary}`}>
                        {stage.count} ({stage.rate}%)
                      </span>
                    </div>
                    <div className={`h-8 rounded-lg overflow-hidden ${theme === 'dark' ? 'bg-slate-700' : 'bg-gray-200'}`}>
                      <div 
                        className={`h-full transition-all duration-500 ${
                          idx === 0 ? 'bg-blue-500' :
                          idx === funnelData.funnel.length - 1 ? 'bg-green-500' :
                          'bg-cyan-500'
                        }`}
                        style={{ width: `${stage.rate}%` }}
                      />
                    </div>
                    {idx < funnelData.funnel.length - 1 && (
                      <div className="absolute -bottom-3 left-1/2 transform -translate-x-1/2">
                        <ArrowRight className={`w-4 h-4 ${textSecondary} rotate-90`} />
                      </div>
                    )}
                  </div>
                ))}
              </div>
              
              {/* Drop-off Alert */}
              {funnelData.biggest_dropoff && (
                <div className={`mt-6 p-4 rounded-lg ${theme === 'dark' ? 'bg-red-500/10 border border-red-500/30' : 'bg-red-50 border border-red-200'}`}>
                  <div className="flex items-center gap-2">
                    <AlertTriangle className="w-5 h-5 text-red-500" />
                    <span className={`font-medium ${theme === 'dark' ? 'text-red-300' : 'text-red-700'}`}>
                      Mayor pérdida: {funnelData.biggest_dropoff}
                    </span>
                  </div>
                  <p className={`text-sm mt-1 ${theme === 'dark' ? 'text-red-400' : 'text-red-600'}`}>
                    {funnelData.dropoff_percentage}% de abandono en esta etapa
                  </p>
                </div>
              )}
              
              {/* Conversion Rate */}
              <div className={`mt-4 p-4 rounded-lg ${theme === 'dark' ? 'bg-green-500/10 border border-green-500/30' : 'bg-green-50 border border-green-200'}`}>
                <div className="flex items-center justify-between">
                  <span className={theme === 'dark' ? 'text-green-300' : 'text-green-700'}>
                    Tasa de conversión total
                  </span>
                  <span className={`text-2xl font-bold ${theme === 'dark' ? 'text-green-400' : 'text-green-600'}`}>
                    {funnelData.conversion_rate}%
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        <div className="grid md:grid-cols-2 gap-6">
          {/* Top Questions */}
          {conversationData && (
            <Card className={cardBg}>
              <CardHeader>
                <CardTitle className={`flex items-center gap-2 ${textPrimary}`}>
                  <HelpCircle className="w-5 h-5 text-blue-400" />
                  Preguntas Más Frecuentes
                </CardTitle>
                <CardDescription className={textSecondary}>
                  {conversationData.total_messages_analyzed} mensajes analizados
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {conversationData.top_questions?.map((q, idx) => {
                    const info = questionLabels[q.category] || { label: q.category, color: 'bg-gray-500' };
                    const maxCount = conversationData.top_questions[0]?.count || 1;
                    const width = (q.count / maxCount) * 100;
                    
                    return (
                      <div key={q.category}>
                        <div className="flex items-center justify-between mb-1">
                          <span className={`text-sm ${textPrimary}`}>{info.label}</span>
                          <span className={`text-sm font-medium ${textSecondary}`}>{q.count}</span>
                        </div>
                        <div className={`h-2 rounded-full overflow-hidden ${theme === 'dark' ? 'bg-slate-700' : 'bg-gray-200'}`}>
                          <div 
                            className={`h-full ${info.color} transition-all duration-500`}
                            style={{ width: `${width}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Top Objections */}
          {conversationData && (
            <Card className={cardBg}>
              <CardHeader>
                <CardTitle className={`flex items-center gap-2 ${textPrimary}`}>
                  <AlertTriangle className="w-5 h-5 text-orange-400" />
                  Objeciones Detectadas
                </CardTitle>
                <CardDescription className={textSecondary}>
                  Razones por las que no agendan
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {conversationData.top_objections?.map((obj, idx) => {
                    const info = objectionLabels[obj.category] || { label: obj.category, color: 'bg-gray-500' };
                    const maxCount = conversationData.top_objections[0]?.count || 1;
                    const width = (obj.count / maxCount) * 100;
                    
                    return (
                      <div key={obj.category}>
                        <div className="flex items-center justify-between mb-1">
                          <span className={`text-sm ${textPrimary}`}>{info.label}</span>
                          <span className={`text-sm font-medium ${textSecondary}`}>{obj.count}</span>
                        </div>
                        <div className={`h-2 rounded-full overflow-hidden ${theme === 'dark' ? 'bg-slate-700' : 'bg-gray-200'}`}>
                          <div 
                            className={`h-full ${info.color} transition-all duration-500`}
                            style={{ width: `${width}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
                
                {/* Recommendations */}
                <div className={`mt-4 p-3 rounded-lg ${theme === 'dark' ? 'bg-yellow-500/10 border border-yellow-500/30' : 'bg-yellow-50 border border-yellow-200'}`}>
                  <p className={`text-xs ${theme === 'dark' ? 'text-yellow-300' : 'text-yellow-700'}`}>
                    <strong>💡 Tip:</strong> Si "precio alto" es común, considera agregar info sobre MSI o promociones en el entrenamiento de IA.
                  </p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
}
