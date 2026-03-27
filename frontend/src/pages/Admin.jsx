import React, { useState, useEffect, useCallback } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { 
  Building2, Users, Calendar, Bot, TrendingUp, CreditCard,
  CheckCircle, Clock, XCircle, RefreshCw, Lock, LayoutDashboard,
  FileText, Settings, Bell, ChevronRight, MessageSquare, MessageCircle,
  DollarSign, AlertTriangle, ArrowUpRight, ArrowDownRight,
  Search, Filter, Eye, Trash2, Edit, X, Save, ChevronLeft
} from 'lucide-react';

const API = process.env.REACT_APP_BACKEND_URL + '/api';
const ADMIN_EMAIL = 'optallvision@gmail.com';

// Sidebar Component
const Sidebar = ({ activeSection, setActiveSection }) => {
  const menuItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'clinics', label: 'Clínicas', icon: Building2 },
    { id: 'billing', label: 'Facturación', icon: CreditCard },
    { id: 'widget', label: 'Widget Ventas', icon: MessageCircle },
    { id: 'logs', label: 'Logs', icon: FileText },
    { id: 'settings', label: 'Configuración', icon: Settings },
  ];

  return (
    <div className="w-64 bg-slate-900 border-r border-slate-800 min-h-screen p-4 fixed left-0 top-0">
      <div className="flex items-center gap-3 mb-8 px-2">
        <div className="w-10 h-10 rounded-lg bg-gradient-to-r from-blue-500 to-purple-600 flex items-center justify-center">
          <Bot className="w-6 h-6 text-white" />
        </div>
        <div>
          <h1 className="text-white font-bold">AI Med Planner</h1>
          <p className="text-gray-500 text-xs">Panel Admin</p>
        </div>
      </div>
      
      <nav className="space-y-1">
        {menuItems.map((item) => (
          <button
            key={item.id}
            onClick={() => setActiveSection(item.id)}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all ${
              activeSection === item.id
                ? 'bg-blue-600 text-white'
                : 'text-gray-400 hover:bg-slate-800 hover:text-white'
            }`}
          >
            <item.icon className="w-5 h-5" />
            <span className="font-medium">{item.label}</span>
          </button>
        ))}
      </nav>
      
      <div className="absolute bottom-4 left-4 right-4">
        <div className="bg-slate-800 rounded-lg p-4">
          <p className="text-gray-400 text-xs mb-2">Admin</p>
          <p className="text-white text-sm font-medium truncate">{ADMIN_EMAIL}</p>
        </div>
      </div>
    </div>
  );
};

// Dashboard Section
const DashboardSection = ({ stats, clinics }) => {
  const mrr = (clinics?.filter(c => c.subscription_status === 'active').length || 0) * 999;
  
  const metrics = [
    { 
      label: 'MRR', 
      value: `$${mrr.toLocaleString()}`, 
      change: '+12%', 
      positive: true,
      icon: DollarSign,
      color: 'from-green-500 to-emerald-600'
    },
    { 
      label: 'Clínicas Activas', 
      value: stats?.clinics?.active || 0, 
      change: `${stats?.clinics?.total || 0} totales`,
      positive: true,
      icon: Building2,
      color: 'from-blue-500 to-cyan-600'
    },
    { 
      label: 'Leads Totales', 
      value: stats?.leads?.total || 0, 
      change: 'Este mes',
      positive: true,
      icon: Users,
      color: 'from-purple-500 to-pink-600'
    },
    { 
      label: 'Citas IA', 
      value: stats?.appointments?.booked_via_ai || 0, 
      change: `de ${stats?.appointments?.total || 0} totales`,
      positive: true,
      icon: Bot,
      color: 'from-orange-500 to-red-600'
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-bold text-white">Dashboard</h2>
        <Button variant="outline" className="border-slate-700 text-gray-300" onClick={() => window.location.reload()}>
          <RefreshCw className="w-4 h-4 mr-2" />
          Actualizar
        </Button>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {metrics.map((metric, i) => (
          <Card key={i} className="bg-slate-800/50 border-slate-700">
            <CardContent className="p-5">
              <div className="flex items-center justify-between mb-3">
                <div className={`w-10 h-10 rounded-lg bg-gradient-to-r ${metric.color} flex items-center justify-center`}>
                  <metric.icon className="w-5 h-5 text-white" />
                </div>
                <span className="text-xs px-2 py-1 rounded-full bg-green-500/20 text-green-400">
                  {metric.change}
                </span>
              </div>
              <p className="text-gray-400 text-sm">{metric.label}</p>
              <p className="text-2xl font-bold text-white">{metric.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Recent Clinics */}
      <Card className="bg-slate-800/50 border-slate-700">
        <CardHeader>
          <CardTitle className="text-white">Clínicas Registradas</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {clinics?.map((clinic, i) => (
              <div key={i} className="flex items-center justify-between p-3 bg-slate-700/30 rounded-lg">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full bg-blue-500/20 flex items-center justify-center">
                    <Building2 className="w-5 h-5 text-blue-400" />
                  </div>
                  <div>
                    <p className="text-white font-medium">{clinic.name}</p>
                    <p className="text-gray-500 text-xs">
                      {clinic.stats?.total_leads || 0} leads • {clinic.stats?.total_appointments || 0} citas
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {clinic.whatsapp_integration?.is_connected && (
                    <span className="px-2 py-1 rounded-full text-xs bg-green-500/20 text-green-400">WhatsApp</span>
                  )}
                  <span className={`px-2 py-1 rounded-full text-xs ${
                    clinic.subscription_status === 'active' ? 'bg-green-500/20 text-green-400' :
                    clinic.subscription_status === 'trial' ? 'bg-yellow-500/20 text-yellow-400' :
                    'bg-gray-500/20 text-gray-400'
                  }`}>
                    {clinic.subscription_status || 'trial'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Activity Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="bg-slate-800/50 border-slate-700">
          <CardHeader>
            <CardTitle className="text-white">Conversión</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-gray-400">Leads → Citas</span>
                <span className="text-white font-bold">
                  {stats?.appointments?.total && stats?.leads?.total 
                    ? Math.round((stats.appointments.total / stats.leads.total) * 100) 
                    : 0}%
                </span>
              </div>
              <div className="w-full bg-slate-700 rounded-full h-2">
                <div 
                  className="bg-blue-500 h-2 rounded-full" 
                  style={{ width: `${stats?.appointments?.total && stats?.leads?.total ? Math.min(100, (stats.appointments.total / stats.leads.total) * 100) : 0}%` }}
                />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-gray-400">Citas vía IA</span>
                <span className="text-white font-bold">
                  {stats?.appointments?.booked_via_ai && stats?.appointments?.total 
                    ? Math.round((stats.appointments.booked_via_ai / stats.appointments.total) * 100) 
                    : 0}%
                </span>
              </div>
              <div className="w-full bg-slate-700 rounded-full h-2">
                <div 
                  className="bg-purple-500 h-2 rounded-full" 
                  style={{ width: `${stats?.appointments?.booked_via_ai && stats?.appointments?.total ? (stats.appointments.booked_via_ai / stats.appointments.total) * 100 : 0}%` }}
                />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-slate-800/50 border-slate-700">
          <CardHeader>
            <CardTitle className="text-white">Estado de Suscripciones</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              <div className="flex items-center justify-between p-3 bg-green-500/10 rounded-lg">
                <span className="text-green-400">Pagando</span>
                <span className="text-white font-bold">{stats?.clinics?.paying || 0}</span>
              </div>
              <div className="flex items-center justify-between p-3 bg-yellow-500/10 rounded-lg">
                <span className="text-yellow-400">Trial</span>
                <span className="text-white font-bold">{stats?.clinics?.trial || 0}</span>
              </div>
              <div className="flex items-center justify-between p-3 bg-gray-500/10 rounded-lg">
                <span className="text-gray-400">Total</span>
                <span className="text-white font-bold">{stats?.clinics?.total || 0}</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

// Clinic Detail Modal
const ClinicDetailModal = ({ clinic, clinicData, onClose, onUpdate, onDelete, loading }) => {
  const [activeTab, setActiveTab] = useState('info');
  const [editing, setEditing] = useState(false);
  const [editData, setEditData] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (clinic) {
      setEditData({
        name: clinic.name || '',
        doctor_name: clinic.doctor_name || '',
        email: clinic.email || '',
        phone: clinic.phone || '',
        subscription_status: clinic.subscription_status || 'trial'
      });
    }
  }, [clinic]);

  const handleSave = async () => {
    setSaving(true);
    await onUpdate(clinic.id, editData);
    setSaving(false);
    setEditing(false);
  };

  const handleDelete = async () => {
    if (window.confirm(`¿Eliminar "${clinic.name}"? Esta acción no se puede deshacer.`)) {
      await onDelete(clinic.id);
      onClose();
    }
  };

  const tabs = [
    { id: 'info', label: 'Info General', icon: Building2 },
    { id: 'conversations', label: 'Conversaciones IA', icon: MessageSquare },
    { id: 'leads', label: 'Leads', icon: Users },
    { id: 'appointments', label: 'Citas', icon: Calendar },
    { id: 'config', label: 'Config IA', icon: Bot },
  ];

  if (!clinic) return null;

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-4">
      <div className="bg-slate-800 rounded-xl w-full max-w-5xl max-h-[90vh] overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-slate-700">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-full bg-blue-500/20 flex items-center justify-center">
              <Building2 className="w-6 h-6 text-blue-400" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-white">{clinic.name}</h2>
              <p className="text-gray-400 text-sm">{clinic.id}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className={`px-3 py-1 rounded-full text-sm ${
              clinic.subscription_status === 'active' ? 'bg-green-500/20 text-green-400' :
              clinic.subscription_status === 'trial' ? 'bg-yellow-500/20 text-yellow-400' :
              'bg-red-500/20 text-red-400'
            }`}>
              {clinic.subscription_status || 'trial'}
            </span>
            <Button variant="ghost" onClick={onClose} className="text-gray-400 hover:text-white">
              <X className="w-5 h-5" />
            </Button>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex gap-1 p-2 border-b border-slate-700 bg-slate-900/50 overflow-x-auto">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-4 py-2 rounded-lg whitespace-nowrap transition-colors ${
                activeTab === tab.id
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-400 hover:bg-slate-700 hover:text-white'
              }`}
            >
              <tab.icon className="w-4 h-4" />
              {tab.label}
            </button>
          ))}
        </div>

        {/* Content */}
        <div className="p-4 overflow-y-auto max-h-[60vh]">
          {loading ? (
            <div className="flex items-center justify-center py-12">
              <RefreshCw className="w-8 h-8 text-blue-500 animate-spin" />
            </div>
          ) : (
            <>
              {/* Info Tab */}
              {activeTab === 'info' && (
                <div className="space-y-6">
                  <div className="flex justify-between items-center">
                    <h3 className="text-lg font-medium text-white">Información General</h3>
                    <div className="flex gap-2">
                      {editing ? (
                        <>
                          <Button variant="ghost" onClick={() => setEditing(false)} className="text-gray-400">
                            Cancelar
                          </Button>
                          <Button onClick={handleSave} disabled={saving} className="bg-blue-600 hover:bg-blue-700">
                            {saving ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4 mr-2" />}
                            Guardar
                          </Button>
                        </>
                      ) : (
                        <>
                          <Button variant="outline" onClick={() => setEditing(true)} className="border-slate-600 text-gray-300">
                            <Edit className="w-4 h-4 mr-2" />
                            Editar
                          </Button>
                          <Button variant="outline" onClick={handleDelete} className="border-red-600 text-red-400 hover:bg-red-600/20">
                            <Trash2 className="w-4 h-4 mr-2" />
                            Eliminar
                          </Button>
                        </>
                      )}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-gray-400 text-sm">Nombre de la Clínica</label>
                      {editing ? (
                        <Input
                          value={editData.name}
                          onChange={(e) => setEditData({...editData, name: e.target.value})}
                          className="bg-slate-700 border-slate-600 text-white mt-1"
                        />
                      ) : (
                        <p className="text-white mt-1">{clinic.name}</p>
                      )}
                    </div>
                    <div>
                      <label className="text-gray-400 text-sm">Doctor</label>
                      {editing ? (
                        <Input
                          value={editData.doctor_name}
                          onChange={(e) => setEditData({...editData, doctor_name: e.target.value})}
                          className="bg-slate-700 border-slate-600 text-white mt-1"
                        />
                      ) : (
                        <p className="text-white mt-1">{clinic.doctor_name || '-'}</p>
                      )}
                    </div>
                    <div>
                      <label className="text-gray-400 text-sm">Email</label>
                      {editing ? (
                        <Input
                          value={editData.email}
                          onChange={(e) => setEditData({...editData, email: e.target.value})}
                          className="bg-slate-700 border-slate-600 text-white mt-1"
                        />
                      ) : (
                        <p className="text-white mt-1">{clinic.email || '-'}</p>
                      )}
                    </div>
                    <div>
                      <label className="text-gray-400 text-sm">Teléfono</label>
                      {editing ? (
                        <Input
                          value={editData.phone}
                          onChange={(e) => setEditData({...editData, phone: e.target.value})}
                          className="bg-slate-700 border-slate-600 text-white mt-1"
                        />
                      ) : (
                        <p className="text-white mt-1">{clinic.phone || '-'}</p>
                      )}
                    </div>
                    <div>
                      <label className="text-gray-400 text-sm">Estado de Suscripción</label>
                      {editing ? (
                        <select
                          value={editData.subscription_status}
                          onChange={(e) => setEditData({...editData, subscription_status: e.target.value})}
                          className="w-full bg-slate-700 border border-slate-600 text-white rounded-lg px-3 py-2 mt-1"
                        >
                          <option value="trial">Trial</option>
                          <option value="active">Activo (Pagando)</option>
                          <option value="cancelled">Cancelado</option>
                          <option value="suspended">Suspendido</option>
                        </select>
                      ) : (
                        <p className="text-white mt-1 capitalize">{clinic.subscription_status || 'trial'}</p>
                      )}
                    </div>
                    <div>
                      <label className="text-gray-400 text-sm">WhatsApp</label>
                      <p className="text-white mt-1">
                        {clinic.whatsapp_integration?.is_connected ? (
                          <span className="text-green-400 flex items-center gap-1">
                            <CheckCircle className="w-4 h-4" /> Conectado
                          </span>
                        ) : (
                          <span className="text-gray-500">No conectado</span>
                        )}
                      </p>
                    </div>
                  </div>

                  {/* Stats */}
                  <div className="grid grid-cols-4 gap-4 mt-6">
                    <div className="bg-slate-700/30 rounded-lg p-4 text-center">
                      <p className="text-2xl font-bold text-white">{clinicData?.leads?.length || clinic.stats?.total_leads || 0}</p>
                      <p className="text-gray-400 text-sm">Leads</p>
                    </div>
                    <div className="bg-slate-700/30 rounded-lg p-4 text-center">
                      <p className="text-2xl font-bold text-white">{clinicData?.appointments?.length || clinic.stats?.total_appointments || 0}</p>
                      <p className="text-gray-400 text-sm">Citas</p>
                    </div>
                    <div className="bg-slate-700/30 rounded-lg p-4 text-center">
                      <p className="text-2xl font-bold text-white">{clinicData?.conversations?.length || 0}</p>
                      <p className="text-gray-400 text-sm">Conversaciones</p>
                    </div>
                    <div className="bg-slate-700/30 rounded-lg p-4 text-center">
                      <p className="text-2xl font-bold text-white">{clinic.stats?.ai_appointments || 0}</p>
                      <p className="text-gray-400 text-sm">Citas IA</p>
                    </div>
                  </div>
                </div>
              )}

              {/* Conversations Tab */}
              {activeTab === 'conversations' && (
                <div className="space-y-4">
                  <h3 className="text-lg font-medium text-white">Historial de Conversaciones IA</h3>
                  {clinicData?.conversations?.length > 0 ? (
                    <div className="space-y-3">
                      {clinicData.conversations.map((conv, i) => (
                        <div key={i} className="bg-slate-700/30 rounded-lg p-4">
                          <div className="flex items-center justify-between mb-2">
                            <div className="flex items-center gap-3">
                              <div className="w-10 h-10 rounded-full bg-purple-500/20 flex items-center justify-center">
                                <MessageSquare className="w-5 h-5 text-purple-400" />
                              </div>
                              <div>
                                <p className="text-white font-medium">{conv.patient_name || 'Paciente'}</p>
                                <p className="text-gray-500 text-sm">{conv.phone}</p>
                              </div>
                            </div>
                            <div className="text-right">
                              <p className="text-gray-400 text-sm">{conv.message_count} mensajes</p>
                              <span className={`px-2 py-1 rounded-full text-xs ${
                                conv.status === 'converted' ? 'bg-green-500/20 text-green-400' :
                                conv.status === 'active' ? 'bg-blue-500/20 text-blue-400' :
                                'bg-gray-500/20 text-gray-400'
                              }`}>
                                {conv.status || 'activo'}
                              </span>
                            </div>
                          </div>
                          <p className="text-gray-300 text-sm bg-slate-600/30 rounded p-2 mt-2">
                            {conv.last_message?.slice(0, 150)}...
                          </p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-center py-12 bg-slate-700/20 rounded-lg">
                      <MessageSquare className="w-12 h-12 text-gray-600 mx-auto mb-3" />
                      <p className="text-gray-400">No hay conversaciones</p>
                    </div>
                  )}
                </div>
              )}

              {/* Leads Tab */}
              {activeTab === 'leads' && (
                <div className="space-y-4">
                  <h3 className="text-lg font-medium text-white">Leads</h3>
                  {clinicData?.leads?.length > 0 ? (
                    <div className="space-y-2">
                      {clinicData.leads.map((lead, i) => (
                        <div key={i} className="flex items-center justify-between p-3 bg-slate-700/30 rounded-lg">
                          <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-full bg-blue-500/20 flex items-center justify-center">
                              <Users className="w-5 h-5 text-blue-400" />
                            </div>
                            <div>
                              <p className="text-white">{lead.name}</p>
                              <p className="text-gray-500 text-sm">{lead.phone}</p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-gray-400 text-sm">{lead.source}</span>
                            <span className={`px-2 py-1 rounded-full text-xs ${
                              lead.status === 'converted' ? 'bg-green-500/20 text-green-400' :
                              lead.status === 'contacted' ? 'bg-blue-500/20 text-blue-400' :
                              'bg-gray-500/20 text-gray-400'
                            }`}>
                              {lead.status || 'nuevo'}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-center py-12 bg-slate-700/20 rounded-lg">
                      <Users className="w-12 h-12 text-gray-600 mx-auto mb-3" />
                      <p className="text-gray-400">No hay leads</p>
                    </div>
                  )}
                </div>
              )}

              {/* Appointments Tab */}
              {activeTab === 'appointments' && (
                <div className="space-y-4">
                  <h3 className="text-lg font-medium text-white">Citas</h3>
                  {clinicData?.appointments?.length > 0 ? (
                    <div className="space-y-2">
                      {clinicData.appointments.map((apt, i) => (
                        <div key={i} className="flex items-center justify-between p-3 bg-slate-700/30 rounded-lg">
                          <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-full bg-green-500/20 flex items-center justify-center">
                              <Calendar className="w-5 h-5 text-green-400" />
                            </div>
                            <div>
                              <p className="text-white">{apt.patient_name}</p>
                              <p className="text-gray-500 text-sm">{apt.appointment_date}</p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            {apt.booked_via_ai && (
                              <span className="px-2 py-1 rounded-full text-xs bg-purple-500/20 text-purple-400">
                                <Bot className="w-3 h-3 inline mr-1" />
                                IA
                              </span>
                            )}
                            <span className={`px-2 py-1 rounded-full text-xs ${
                              apt.status === 'confirmed' ? 'bg-green-500/20 text-green-400' :
                              apt.status === 'pending' ? 'bg-yellow-500/20 text-yellow-400' :
                              'bg-red-500/20 text-red-400'
                            }`}>
                              {apt.status || 'pending'}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-center py-12 bg-slate-700/20 rounded-lg">
                      <Calendar className="w-12 h-12 text-gray-600 mx-auto mb-3" />
                      <p className="text-gray-400">No hay citas</p>
                    </div>
                  )}
                </div>
              )}

              {/* Config Tab */}
              {activeTab === 'config' && (
                <div className="space-y-4">
                  <h3 className="text-lg font-medium text-white">Configuración de IA</h3>
                  <div className="bg-slate-700/30 rounded-lg p-4">
                    <p className="text-gray-400 text-sm mb-2">Estado de Integraciones</p>
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-white">WhatsApp Business</span>
                        {clinic.whatsapp_integration?.is_connected ? (
                          <span className="text-green-400 flex items-center gap-1">
                            <CheckCircle className="w-4 h-4" /> Conectado
                          </span>
                        ) : (
                          <span className="text-gray-500">No conectado</span>
                        )}
                      </div>
                      <div className="flex items-center justify-between">
                        <span className="text-white">Google Calendar</span>
                        {clinic.calendar_integration?.is_connected ? (
                          <span className="text-green-400 flex items-center gap-1">
                            <CheckCircle className="w-4 h-4" /> Conectado
                          </span>
                        ) : (
                          <span className="text-gray-500">No conectado</span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="bg-slate-700/30 rounded-lg p-4">
                    <p className="text-gray-400 text-sm mb-2">Entrenamiento IA</p>
                    <p className="text-gray-300 text-sm">
                      {clinicData?.training ? 
                        `${clinicData.training.inventory?.length || 0} servicios configurados` : 
                        'No configurado'}
                    </p>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};

// Clinics Section
const ClinicsSection = ({ clinics, onRefresh, token }) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [filterStatus, setFilterStatus] = useState('all');
  const [selectedClinic, setSelectedClinic] = useState(null);
  const [clinicData, setClinicData] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const filteredClinics = clinics?.filter(c => {
    const matchesSearch = c.name?.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesFilter = filterStatus === 'all' || c.subscription_status === filterStatus;
    return matchesSearch && matchesFilter;
  }) || [];

  const loadClinicDetail = async (clinic) => {
    setSelectedClinic(clinic);
    setLoadingDetail(true);
    
    try {
      const headers = token ? { Authorization: `Bearer ${token}` } : {};
      
      const [leadsRes, aptsRes, convsRes] = await Promise.all([
        fetch(`${API}/clinic/${clinic.id}/leads`, { headers }).then(r => r.ok ? r.json() : []),
        fetch(`${API}/clinic/${clinic.id}/appointments`, { headers }).then(r => r.ok ? r.json() : []),
        fetch(`${API}/clinic/${clinic.id}/conversations`, { headers }).then(r => r.ok ? r.json() : [])
      ]);
      
      setClinicData({
        leads: leadsRes || [],
        appointments: aptsRes || [],
        conversations: convsRes || []
      });
    } catch (error) {
      console.error('Error loading clinic data:', error);
      setClinicData({ leads: [], appointments: [], conversations: [] });
    }
    
    setLoadingDetail(false);
  };

  const updateClinic = async (clinicId, data) => {
    try {
      await fetch(`${API}/admin/clinic/${clinicId}?admin_email=${ADMIN_EMAIL}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      onRefresh();
    } catch (error) {
      console.error('Error updating clinic:', error);
    }
  };

  const deleteClinic = async (clinicId) => {
    try {
      await fetch(`${API}/admin/clinic/${clinicId}?admin_email=${ADMIN_EMAIL}`, {
        method: 'DELETE'
      });
      onRefresh();
    } catch (error) {
      console.error('Error deleting clinic:', error);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-bold text-white">Clínicas</h2>
        <div className="flex items-center gap-3">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
            <Input
              placeholder="Buscar..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-10 bg-slate-800 border-slate-700 text-white w-48"
            />
          </div>
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="bg-slate-800 border border-slate-700 text-white rounded-lg px-3 py-2"
          >
            <option value="all">Todos</option>
            <option value="active">Activos</option>
            <option value="trial">Trial</option>
            <option value="cancelled">Cancelados</option>
          </select>
        </div>
      </div>

      <Card className="bg-slate-800/50 border-slate-700">
        <CardContent className="p-0">
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-700">
                <th className="text-left p-4 text-gray-400 font-medium">Clínica</th>
                <th className="text-left p-4 text-gray-400 font-medium">Estado</th>
                <th className="text-left p-4 text-gray-400 font-medium">Leads</th>
                <th className="text-left p-4 text-gray-400 font-medium">Citas</th>
                <th className="text-left p-4 text-gray-400 font-medium">WhatsApp</th>
                <th className="text-left p-4 text-gray-400 font-medium">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {filteredClinics.map((clinic) => (
                <tr 
                  key={clinic.id} 
                  className="border-b border-slate-700/50 hover:bg-slate-700/30 cursor-pointer transition-colors"
                  onClick={() => loadClinicDetail(clinic)}
                >
                  <td className="p-4">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-full bg-blue-500/20 flex items-center justify-center">
                        <Building2 className="w-5 h-5 text-blue-400" />
                      </div>
                      <div>
                        <p className="text-white font-medium">{clinic.name}</p>
                        <p className="text-gray-500 text-xs">{clinic.id?.slice(0, 8)}...</p>
                      </div>
                    </div>
                  </td>
                  <td className="p-4">
                    <span className={`px-2 py-1 rounded-full text-xs ${
                      clinic.subscription_status === 'active' ? 'bg-green-500/20 text-green-400' :
                      clinic.subscription_status === 'trial' ? 'bg-yellow-500/20 text-yellow-400' :
                      'bg-red-500/20 text-red-400'
                    }`}>
                      {clinic.subscription_status || 'trial'}
                    </span>
                  </td>
                  <td className="p-4 text-white">{clinic.stats?.total_leads || 0}</td>
                  <td className="p-4 text-white">{clinic.stats?.total_appointments || 0}</td>
                  <td className="p-4">
                    {clinic.whatsapp_integration?.is_connected ? (
                      <CheckCircle className="w-5 h-5 text-green-500" />
                    ) : (
                      <XCircle className="w-5 h-5 text-gray-500" />
                    )}
                  </td>
                  <td className="p-4">
                    <Button 
                      size="sm" 
                      variant="ghost" 
                      className="text-blue-400"
                      onClick={(e) => { e.stopPropagation(); loadClinicDetail(clinic); }}
                    >
                      <Eye className="w-4 h-4 mr-1" />
                      Ver
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {filteredClinics.length === 0 && (
            <div className="text-center py-12">
              <Building2 className="w-12 h-12 text-gray-600 mx-auto mb-3" />
              <p className="text-gray-400">No se encontraron clínicas</p>
            </div>
          )}
        </CardContent>
      </Card>

      {selectedClinic && (
        <ClinicDetailModal
          clinic={selectedClinic}
          clinicData={clinicData}
          loading={loadingDetail}
          onClose={() => setSelectedClinic(null)}
          onUpdate={updateClinic}
          onDelete={deleteClinic}
        />
      )}
    </div>
  );
};

// Billing Section
const BillingSection = ({ clinics, stats }) => {
  const mrr = (clinics?.filter(c => c.subscription_status === 'active').length || 0) * 999;
  const churnRate = 2.5;

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold text-white">Facturación</h2>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="bg-gradient-to-br from-green-500/20 to-emerald-600/20 border-green-500/30">
          <CardContent className="p-6">
            <p className="text-green-400 text-sm mb-1">MRR</p>
            <p className="text-3xl font-bold text-white">${mrr.toLocaleString()}</p>
            <p className="text-green-400 text-sm mt-2">
              {stats?.clinics?.paying || 0} clínicas pagando
            </p>
          </CardContent>
        </Card>
        
        <Card className="bg-gradient-to-br from-blue-500/20 to-cyan-600/20 border-blue-500/30">
          <CardContent className="p-6">
            <p className="text-blue-400 text-sm mb-1">ARR Proyectado</p>
            <p className="text-3xl font-bold text-white">${(mrr * 12).toLocaleString()}</p>
            <p className="text-blue-400 text-sm mt-2">Anual</p>
          </CardContent>
        </Card>
        
        <Card className="bg-gradient-to-br from-purple-500/20 to-pink-600/20 border-purple-500/30">
          <CardContent className="p-6">
            <p className="text-purple-400 text-sm mb-1">Churn Rate</p>
            <p className="text-3xl font-bold text-white">{churnRate}%</p>
            <p className="text-green-400 text-sm mt-2 flex items-center gap-1">
              <ArrowDownRight className="w-4 h-4" />
              -0.5% vs mes anterior
            </p>
          </CardContent>
        </Card>
      </div>

      <Card className="bg-slate-800/50 border-slate-700">
        <CardHeader>
          <CardTitle className="text-white">Estado de Suscripciones</CardTitle>
        </CardHeader>
        <CardContent>
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-700">
                <th className="text-left p-3 text-gray-400">Clínica</th>
                <th className="text-left p-3 text-gray-400">Plan</th>
                <th className="text-left p-3 text-gray-400">Estado</th>
                <th className="text-left p-3 text-gray-400">Monto</th>
              </tr>
            </thead>
            <tbody>
              {clinics?.map((clinic, i) => (
                <tr key={i} className="border-b border-slate-700/50">
                  <td className="p-3 text-white">{clinic.name}</td>
                  <td className="p-3 text-gray-400">Pro</td>
                  <td className="p-3">
                    <span className={`px-2 py-1 rounded-full text-xs ${
                      clinic.subscription_status === 'active' ? 'bg-green-500/20 text-green-400' :
                      clinic.subscription_status === 'trial' ? 'bg-yellow-500/20 text-yellow-400' :
                      'bg-red-500/20 text-red-400'
                    }`}>
                      {clinic.subscription_status || 'trial'}
                    </span>
                  </td>
                  <td className="p-3 text-white">
                    {clinic.subscription_status === 'active' ? '$999/mes' : '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
};

// Logs Section  
const LogsSection = () => {
  const logs = [
    { time: '2026-02-02 12:45', type: 'success', message: 'Cita agendada vía WhatsApp', clinic: 'Optall Vision' },
    { time: '2026-02-02 12:30', type: 'info', message: 'Nuevo lead: Roco Madono', clinic: 'Optall Vision' },
    { time: '2026-02-02 11:15', type: 'success', message: 'Recordatorio enviado', clinic: 'Optall Vision' },
    { time: '2026-02-02 10:00', type: 'info', message: 'Login admin', clinic: 'Sistema' },
  ];

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold text-white">Logs del Sistema</h2>
      
      <Card className="bg-slate-800/50 border-slate-700">
        <CardContent className="p-0 font-mono text-sm">
          {logs.map((log, i) => (
            <div key={i} className={`p-3 border-b border-slate-700/50 flex items-center gap-3 ${
              log.type === 'error' ? 'bg-red-500/5' :
              log.type === 'warning' ? 'bg-yellow-500/5' :
              log.type === 'success' ? 'bg-green-500/5' : ''
            }`}>
              <span className="text-gray-500 text-xs w-32">{log.time}</span>
              <span className={`px-2 py-0.5 rounded text-xs uppercase w-16 text-center ${
                log.type === 'error' ? 'bg-red-500/20 text-red-400' :
                log.type === 'warning' ? 'bg-yellow-500/20 text-yellow-400' :
                log.type === 'success' ? 'bg-green-500/20 text-green-400' :
                'bg-blue-500/20 text-blue-400'
              }`}>
                {log.type}
              </span>
              <span className="text-gray-300 flex-1">{log.message}</span>
              <span className="text-gray-500 text-xs">{log.clinic}</span>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
};

// Settings Section
const SettingsSection = () => {
  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold text-white">Configuración</h2>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="bg-slate-800/50 border-slate-700">
          <CardHeader>
            <CardTitle className="text-white">General</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="text-gray-400 text-sm">Email Admin</label>
              <Input value={ADMIN_EMAIL} disabled className="bg-slate-700 border-slate-600 text-white mt-1" />
            </div>
            <div>
              <label className="text-gray-400 text-sm">Días de Trial</label>
              <Input type="number" defaultValue={14} className="bg-slate-700 border-slate-600 text-white mt-1" />
            </div>
          </CardContent>
        </Card>

        <Card className="bg-slate-800/50 border-slate-700">
          <CardHeader>
            <CardTitle className="text-white">Planes</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <div className="flex items-center justify-between p-2 bg-slate-700/30 rounded">
              <span className="text-white">Básico</span>
              <span className="text-gray-400">$499/mes</span>
            </div>
            <div className="flex items-center justify-between p-2 bg-slate-700/30 rounded">
              <span className="text-white">Pro</span>
              <span className="text-gray-400">$999/mes</span>
            </div>
            <div className="flex items-center justify-between p-2 bg-slate-700/30 rounded">
              <span className="text-white">Enterprise</span>
              <span className="text-gray-400">$2,499/mes</span>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

// Widget Sales Section
const WidgetSection = () => {
  const [config, setConfig] = useState({
    enabled: true,
    company_name: 'AI Med Planner',
    tagline: 'Software de automatización para consultorios médicos',
    welcome_message: '¡Hola! 👋 Soy el asistente de AI Med Planner. ¿Eres médico o tienes un consultorio?',
    features: ['IA que responde WhatsApp 24/7', 'Agenda citas automáticamente', 'Envía recordatorios'],
    plans: [
      { name: 'Básico', price: '1,499', currency: 'MXN', period: 'mes', features: '1 doctor, 500 conversaciones' },
      { name: 'Pro', price: '2,999', currency: 'MXN', period: 'mes', features: '3 doctores, ilimitado' }
    ],
    free_trial: '14 días gratis',
    contact_email: 'contacto@aimedplanner.com',
    contact_phone: '+52 55 4916 8798',
    contact_whatsapp: '5549168798'
  });
  const [leads, setLeads] = useState([]);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState('config');

  useEffect(() => {
    fetchConfig();
    fetchLeads();
  }, []);

  const fetchConfig = async () => {
    try {
      const res = await fetch(`${API}/widget-config`);
      if (res.ok) {
        const data = await res.json();
        if (data && Object.keys(data).length > 0) {
          setConfig(prev => ({ ...prev, ...data }));
        }
      }
    } catch (e) { console.error(e); }
  };

  const fetchLeads = async () => {
    try {
      const res = await fetch(`${API}/admin/sales-leads`);
      if (res.ok) {
        const data = await res.json();
        setLeads(data.leads || []);
      }
    } catch (e) { console.error(e); }
  };

  const saveConfig = async () => {
    setSaving(true);
    try {
      const res = await fetch(`${API}/widget-config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config)
      });
      if (res.ok) alert('✅ Configuración guardada');
    } catch (e) { alert('❌ Error'); }
    setSaving(false);
  };

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold text-white">Widget de Ventas</h2>
      
      {/* Tabs */}
      <div className="flex space-x-4 border-b border-slate-700">
        <button
          onClick={() => setActiveTab('config')}
          className={`pb-3 px-4 font-medium ${activeTab === 'config' ? 'border-b-2 border-blue-500 text-white' : 'text-gray-400'}`}
        >
          Configuración
        </button>
        <button
          onClick={() => setActiveTab('leads')}
          className={`pb-3 px-4 font-medium ${activeTab === 'leads' ? 'border-b-2 border-blue-500 text-white' : 'text-gray-400'}`}
        >
          Leads ({leads.length})
        </button>
      </div>

      {activeTab === 'config' ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card className="bg-slate-800/50 border-slate-700">
            <CardHeader>
              <CardTitle className="text-white">Información del Producto</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className="text-gray-400 text-sm">Nombre</label>
                <Input 
                  value={config.company_name} 
                  onChange={(e) => setConfig({...config, company_name: e.target.value})}
                  className="bg-slate-700 border-slate-600 text-white mt-1" 
                />
              </div>
              <div>
                <label className="text-gray-400 text-sm">Descripción</label>
                <Input 
                  value={config.tagline} 
                  onChange={(e) => setConfig({...config, tagline: e.target.value})}
                  className="bg-slate-700 border-slate-600 text-white mt-1" 
                />
              </div>
              <div>
                <label className="text-gray-400 text-sm">Mensaje de Bienvenida</label>
                <textarea 
                  value={config.welcome_message} 
                  onChange={(e) => setConfig({...config, welcome_message: e.target.value})}
                  rows={3}
                  className="w-full bg-slate-700 border-slate-600 text-white mt-1 px-3 py-2 rounded-md" 
                />
              </div>
              <div>
                <label className="text-gray-400 text-sm">Prueba Gratis</label>
                <Input 
                  value={config.free_trial} 
                  onChange={(e) => setConfig({...config, free_trial: e.target.value})}
                  className="bg-slate-700 border-slate-600 text-white mt-1" 
                />
              </div>
            </CardContent>
          </Card>

          <Card className="bg-slate-800/50 border-slate-700">
            <CardHeader>
              <CardTitle className="text-white">Contacto</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className="text-gray-400 text-sm">Email</label>
                <Input 
                  value={config.contact_email} 
                  onChange={(e) => setConfig({...config, contact_email: e.target.value})}
                  className="bg-slate-700 border-slate-600 text-white mt-1" 
                />
              </div>
              <div>
                <label className="text-gray-400 text-sm">Teléfono</label>
                <Input 
                  value={config.contact_phone} 
                  onChange={(e) => setConfig({...config, contact_phone: e.target.value})}
                  className="bg-slate-700 border-slate-600 text-white mt-1" 
                />
              </div>
              <div>
                <label className="text-gray-400 text-sm">WhatsApp</label>
                <Input 
                  value={config.contact_whatsapp} 
                  onChange={(e) => setConfig({...config, contact_whatsapp: e.target.value})}
                  className="bg-slate-700 border-slate-600 text-white mt-1" 
                />
              </div>
              <Button onClick={saveConfig} disabled={saving} className="w-full bg-blue-600 hover:bg-blue-700">
                {saving ? 'Guardando...' : 'Guardar Configuración'}
              </Button>
            </CardContent>
          </Card>
        </div>
      ) : (
        <Card className="bg-slate-800/50 border-slate-700">
          <CardHeader>
            <CardTitle className="text-white">Leads del Widget</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="text-left text-gray-400 border-b border-slate-700">
                    <th className="pb-3">Nombre</th>
                    <th className="pb-3">Teléfono</th>
                    <th className="pb-3">Email</th>
                    <th className="pb-3">Especialidad</th>
                    <th className="pb-3">Fecha</th>
                  </tr>
                </thead>
                <tbody>
                  {leads.map(lead => (
                    <tr key={lead.id} className="text-white border-b border-slate-700/50">
                      <td className="py-3">{lead.name}</td>
                      <td className="py-3">{lead.phone}</td>
                      <td className="py-3 text-gray-400">{lead.email || '-'}</td>
                      <td className="py-3 text-gray-400">{lead.specialty || '-'}</td>
                      <td className="py-3 text-gray-400">{new Date(lead.created_at).toLocaleDateString('es-MX')}</td>
                    </tr>
                  ))}
                  {leads.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-8 text-center text-gray-500">
                        No hay leads aún
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
};

// Main Component
export default function Admin() {
  const [authenticated, setAuthenticated] = useState(false);
  const [email, setEmail] = useState('');
  const [activeSection, setActiveSection] = useState('dashboard');
  const [stats, setStats] = useState(null);
  const [clinics, setClinics] = useState([]);
  const [loading, setLoading] = useState(false);
  const [token, setToken] = useState(null);

  const authenticate = async () => {
    if (email === ADMIN_EMAIL) {
      setAuthenticated(true);
      
      // Get token for API calls
      try {
        const loginRes = await fetch(`${API}/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: ADMIN_EMAIL, password: 'Ca235689$' })
        });
        if (loginRes.ok) {
          const loginData = await loginRes.json();
          setToken(loginData.token);
        }
      } catch (e) {
        console.log('Could not get token');
      }
      
      loadData();
    } else {
      alert('Email no autorizado');
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const [statsRes, clinicsRes] = await Promise.all([
        fetch(`${API}/admin/stats?admin_email=${ADMIN_EMAIL}`).then(r => r.json()),
        fetch(`${API}/admin/clinics?admin_email=${ADMIN_EMAIL}`).then(r => r.json())
      ]);
      setStats(statsRes);
      setClinics(clinicsRes.clinics || []);
    } catch (error) {
      console.error('Error:', error);
    }
    setLoading(false);
  };

  if (!authenticated) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 flex items-center justify-center p-4">
        <Card className="bg-slate-800/50 border-slate-700 w-full max-w-md">
          <CardHeader className="text-center">
            <div className="w-16 h-16 rounded-full bg-gradient-to-r from-blue-500 to-purple-600 flex items-center justify-center mx-auto mb-4">
              <Lock className="w-8 h-8 text-white" />
            </div>
            <CardTitle className="text-white text-2xl">Panel de Administración</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <Input
              type="email"
              placeholder="Email de administrador"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="bg-slate-700 border-slate-600 text-white"
              onKeyPress={(e) => e.key === 'Enter' && authenticate()}
            />
            <Button onClick={authenticate} className="w-full bg-blue-600 hover:bg-blue-700">
              Acceder
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900">
      <Sidebar activeSection={activeSection} setActiveSection={setActiveSection} />
      
      <main className="ml-64 p-6">
        {loading ? (
          <div className="flex items-center justify-center h-64">
            <RefreshCw className="w-8 h-8 text-blue-500 animate-spin" />
          </div>
        ) : (
          <>
            {activeSection === 'dashboard' && <DashboardSection stats={stats} clinics={clinics} />}
            {activeSection === 'clinics' && <ClinicsSection clinics={clinics} onRefresh={loadData} token={token} />}
            {activeSection === 'billing' && <BillingSection clinics={clinics} stats={stats} />}
            {activeSection === 'widget' && <WidgetSection />}
            {activeSection === 'logs' && <LogsSection />}
            {activeSection === 'settings' && <SettingsSection />}
          </>
        )}
      </main>
    </div>
  );
}
