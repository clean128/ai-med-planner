import React, { useState, useEffect } from 'react';
import { MessageCircle, Save, Loader2, DollarSign, Info, Phone, Mail, Globe } from 'lucide-react';

const API = process.env.REACT_APP_BACKEND_URL;

export default function WidgetConfig() {
  const [config, setConfig] = useState({
    enabled: true,
    company_name: 'AI Med Planner',
    tagline: 'Software de automatización para consultorios médicos',
    welcome_message: '¡Hola! 👋 Soy el asistente de AI Med Planner. ¿Eres médico o tienes un consultorio? Te puedo ayudar con información sobre cómo automatizar tu agenda.',
    
    // Features
    features: [
      'IA que responde WhatsApp 24/7',
      'Agenda citas automáticamente',
      'Envía recordatorios de citas',
      'Reduce no-shows hasta 40%',
      'Mensajes de voz con IA'
    ],
    
    // Pricing
    plans: [
      { name: 'Plan Básico', price: '1,499', currency: 'MXN', period: 'mes', features: '1 doctor, 500 conversaciones' },
      { name: 'Plan Pro', price: '2,999', currency: 'MXN', period: 'mes', features: '3 doctores, ilimitado' },
      { name: 'Plan Clínica', price: '5,999', currency: 'MXN', period: 'mes', features: '10 doctores, multi-sucursal' }
    ],
    free_trial: '14 días gratis',
    
    // Contact
    contact_email: 'contacto@aimedplanner.com',
    contact_phone: '+52 55 4916 8798',
    contact_whatsapp: '5549168798',
    calendly_url: '',
    
    // Notifications
    notify_whatsapp: '5215541851511',
    notify_email: ''
  });
  
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState('general');

  useEffect(() => {
    fetchConfig();
  }, []);

  const fetchConfig = async () => {
    try {
      const response = await fetch(`${API}/api/widget-config`);
      if (response.ok) {
        const data = await response.json();
        if (data && Object.keys(data).length > 0) {
          setConfig(prev => ({ ...prev, ...data }));
        }
      }
    } catch (error) {
      console.error('Error fetching config:', error);
    }
  };

  const saveConfig = async () => {
    setSaving(true);
    try {
      const response = await fetch(`${API}/api/widget-config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config)
      });
      if (response.ok) {
        alert('✅ Configuración guardada');
      } else {
        alert('❌ Error guardando');
      }
    } catch (error) {
      alert('❌ Error: ' + error.message);
    } finally {
      setSaving(false);
    }
  };

  const updatePlan = (index, field, value) => {
    const newPlans = [...config.plans];
    newPlans[index] = { ...newPlans[index], [field]: value };
    setConfig({ ...config, plans: newPlans });
  };

  const addPlan = () => {
    setConfig({
      ...config,
      plans: [...config.plans, { name: 'Nuevo Plan', price: '0', currency: 'MXN', period: 'mes', features: '' }]
    });
  };

  const removePlan = (index) => {
    const newPlans = config.plans.filter((_, i) => i !== index);
    setConfig({ ...config, plans: newPlans });
  };

  const updateFeature = (index, value) => {
    const newFeatures = [...config.features];
    newFeatures[index] = value;
    setConfig({ ...config, features: newFeatures });
  };

  const addFeature = () => {
    setConfig({ ...config, features: [...config.features, ''] });
  };

  const removeFeature = (index) => {
    const newFeatures = config.features.filter((_, i) => i !== index);
    setConfig({ ...config, features: newFeatures });
  };

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <div className="w-10 h-10 bg-gradient-to-r from-cyan-500 to-blue-600 rounded-xl flex items-center justify-center">
            <MessageCircle className="w-6 h-6 text-white" />
          </div>
          Configurar Widget de Ventas
        </h1>
        <p className="text-gray-600 mt-1">Personaliza el chatbot que aparece en la landing page</p>
      </div>

      {/* Tabs */}
      <div className="flex space-x-4 mb-6 border-b">
        {[
          { id: 'general', label: 'General', icon: Info },
          { id: 'pricing', label: 'Precios', icon: DollarSign },
          { id: 'contact', label: 'Contacto', icon: Phone }
        ].map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`pb-3 px-4 font-medium flex items-center gap-2 ${activeTab === tab.id ? 'border-b-2 border-blue-500 text-blue-600' : 'text-gray-500'}`}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
          </button>
        ))}
      </div>

      <div className="bg-white rounded-xl shadow-sm border p-6 space-y-6">
        {activeTab === 'general' && (
          <>
            <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
              <div>
                <p className="font-medium">Widget Activo</p>
                <p className="text-sm text-gray-500">Mostrar el chatbot en la landing page</p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.enabled}
                  onChange={(e) => setConfig({ ...config, enabled: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-11 h-6 bg-gray-200 peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
              </label>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Nombre del Producto</label>
              <input
                type="text"
                value={config.company_name}
                onChange={(e) => setConfig({ ...config, company_name: e.target.value })}
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Descripción corta</label>
              <input
                type="text"
                value={config.tagline}
                onChange={(e) => setConfig({ ...config, tagline: e.target.value })}
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Mensaje de Bienvenida</label>
              <textarea
                value={config.welcome_message}
                onChange={(e) => setConfig({ ...config, welcome_message: e.target.value })}
                rows={4}
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-3">
                <label className="block text-sm font-medium text-gray-700">Características del Producto</label>
                <button
                  onClick={addFeature}
                  className="text-sm text-blue-600 hover:underline"
                >
                  + Agregar
                </button>
              </div>
              <div className="space-y-2">
                {config.features.map((feature, idx) => (
                  <div key={idx} className="flex gap-2">
                    <input
                      type="text"
                      value={feature}
                      onChange={(e) => updateFeature(idx, e.target.value)}
                      placeholder="Ej: IA que responde 24/7"
                      className="flex-1 px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500"
                    />
                    <button
                      onClick={() => removeFeature(idx)}
                      className="px-3 py-2 text-red-500 hover:bg-red-50 rounded-lg"
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Prueba Gratis</label>
              <input
                type="text"
                value={config.free_trial}
                onChange={(e) => setConfig({ ...config, free_trial: e.target.value })}
                placeholder="Ej: 14 días gratis"
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </>
        )}

        {activeTab === 'pricing' && (
          <>
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-medium">Planes y Precios</h3>
              <button
                onClick={addPlan}
                className="px-4 py-2 bg-blue-50 text-blue-600 rounded-lg hover:bg-blue-100"
              >
                + Agregar Plan
              </button>
            </div>

            <div className="space-y-4">
              {config.plans.map((plan, idx) => (
                <div key={idx} className="p-4 bg-gray-50 rounded-lg space-y-3">
                  <div className="flex items-center justify-between">
                    <input
                      type="text"
                      value={plan.name}
                      onChange={(e) => updatePlan(idx, 'name', e.target.value)}
                      placeholder="Nombre del plan"
                      className="font-medium bg-transparent border-b border-gray-300 focus:border-blue-500 outline-none"
                    />
                    <button
                      onClick={() => removePlan(idx)}
                      className="text-red-500 hover:bg-red-50 px-2 py-1 rounded"
                    >
                      Eliminar
                    </button>
                  </div>
                  
                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <label className="text-xs text-gray-500">Precio</label>
                      <input
                        type="text"
                        value={plan.price}
                        onChange={(e) => updatePlan(idx, 'price', e.target.value)}
                        className="w-full px-3 py-2 border rounded-lg"
                      />
                    </div>
                    <div>
                      <label className="text-xs text-gray-500">Moneda</label>
                      <select
                        value={plan.currency}
                        onChange={(e) => updatePlan(idx, 'currency', e.target.value)}
                        className="w-full px-3 py-2 border rounded-lg"
                      >
                        <option value="MXN">MXN</option>
                        <option value="USD">USD</option>
                        <option value="EUR">EUR</option>
                      </select>
                    </div>
                    <div>
                      <label className="text-xs text-gray-500">Periodo</label>
                      <select
                        value={plan.period}
                        onChange={(e) => updatePlan(idx, 'period', e.target.value)}
                        className="w-full px-3 py-2 border rounded-lg"
                      >
                        <option value="mes">Mensual</option>
                        <option value="año">Anual</option>
                      </select>
                    </div>
                  </div>
                  
                  <div>
                    <label className="text-xs text-gray-500">Incluye</label>
                    <input
                      type="text"
                      value={plan.features}
                      onChange={(e) => updatePlan(idx, 'features', e.target.value)}
                      placeholder="Ej: 3 doctores, ilimitado"
                      className="w-full px-3 py-2 border rounded-lg"
                    />
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {activeTab === 'contact' && (
          <>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Email de Contacto</label>
              <input
                type="email"
                value={config.contact_email}
                onChange={(e) => setConfig({ ...config, contact_email: e.target.value })}
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Teléfono de Contacto</label>
              <input
                type="tel"
                value={config.contact_phone}
                onChange={(e) => setConfig({ ...config, contact_phone: e.target.value })}
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">WhatsApp para Demos</label>
              <input
                type="tel"
                value={config.contact_whatsapp}
                onChange={(e) => setConfig({ ...config, contact_whatsapp: e.target.value })}
                placeholder="5549168798"
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">URL de Calendly (opcional)</label>
              <input
                type="url"
                value={config.calendly_url}
                onChange={(e) => setConfig({ ...config, calendly_url: e.target.value })}
                placeholder="https://calendly.com/tuempresa"
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <hr />
            
            <h3 className="font-medium text-gray-900">Notificaciones de Leads</h3>
            
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">WhatsApp para Notificaciones</label>
              <input
                type="tel"
                value={config.notify_whatsapp}
                onChange={(e) => setConfig({ ...config, notify_whatsapp: e.target.value })}
                placeholder="5215541851511"
                className="w-full px-4 py-3 border rounded-lg focus:ring-2 focus:ring-blue-500"
              />
              <p className="text-xs text-gray-500 mt-1">Recibe un WhatsApp cuando un doctor deje sus datos</p>
            </div>
          </>
        )}

        <button
          onClick={saveConfig}
          disabled={saving}
          className="w-full py-3 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-lg font-medium hover:opacity-90 disabled:opacity-50 flex items-center justify-center"
        >
          {saving ? (
            <>
              <Loader2 className="w-5 h-5 mr-2 animate-spin" />
              Guardando...
            </>
          ) : (
            <>
              <Save className="w-5 h-5 mr-2" />
              Guardar Configuración
            </>
          )}
        </button>
      </div>
    </div>
  );
}
