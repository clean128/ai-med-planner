import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../components/ui/card';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Textarea } from '../components/ui/textarea';
import { 
  Building2, User, MapPin, Phone, Palette, Upload,
  Calendar, MessageSquare, CheckCircle, ArrowRight, 
  ArrowLeft, Loader2, Stethoscope, Clock, DollarSign,
  Bot, Sparkles
} from 'lucide-react';

const API_URL = process.env.REACT_APP_BACKEND_URL;

const SPECIALTIES = [
  { id: 'oftalmologia', name: 'Oftalmología', icon: '👁️' },
  { id: 'odontologia', name: 'Odontología', icon: '🦷' },
  { id: 'dermatologia', name: 'Dermatología', icon: '✨' },
  { id: 'cirugia_plastica', name: 'Cirugía Plástica', icon: '💉' },
  { id: 'ginecologia', name: 'Ginecología', icon: '🩺' },
  { id: 'pediatria', name: 'Pediatría', icon: '👶' },
  { id: 'medicina_general', name: 'Medicina General', icon: '🏥' },
  { id: 'otro', name: 'Otra Especialidad', icon: '➕' }
];

const SPECIALTY_SERVICES = {
  oftalmologia: [
    { name: 'Consulta primera vez', price: '$2,500', duration: 30 },
    { name: 'LASIK (ambos ojos)', price: '$40,000 - $45,000', duration: 60 },
    { name: 'SMILE (ambos ojos)', price: '$45,000 - $50,000', duration: 60 },
    { name: 'Cirugía de catarata', price: '$35,000 - $45,000', duration: 45 }
  ],
  odontologia: [
    { name: 'Limpieza dental', price: '$800 - $1,200', duration: 45 },
    { name: 'Blanqueamiento', price: '$3,000 - $5,000', duration: 60 },
    { name: 'Implante dental', price: '$15,000 - $25,000', duration: 90 },
    { name: 'Ortodoncia', price: '$30,000 - $50,000', duration: 30 }
  ],
  dermatologia: [
    { name: 'Consulta dermatológica', price: '$1,500 - $2,000', duration: 30 },
    { name: 'Botox', price: '$4,000 - $8,000', duration: 30 },
    { name: 'Láser facial', price: '$3,000 - $6,000', duration: 45 },
    { name: 'Peeling químico', price: '$2,000 - $4,000', duration: 30 }
  ],
  cirugia_plastica: [
    { name: 'Consulta evaluación', price: '$2,000 - $3,000', duration: 45 },
    { name: 'Rinoplastia', price: '$50,000 - $80,000', duration: 120 },
    { name: 'Liposucción', price: '$40,000 - $70,000', duration: 120 },
    { name: 'Aumento de senos', price: '$60,000 - $90,000', duration: 120 }
  ]
};

export default function Onboarding() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  
  const [clinicData, setClinicData] = useState({
    name: '',
    specialty: '',
    doctor_name: '',
    phone: '',
    email: '',
    address: '',
    city: '',
    state: ''
  });
  
  const [brandData, setBrandData] = useState({
    logo_url: '',
    primary_color: '#10b981',
    secondary_color: '#1e40af'
  });
  
  const [services, setServices] = useState([]);
  
  const [integrations, setIntegrations] = useState({
    whatsapp_connected: false,
    calendar_connected: false
  });
  
  const [testMessage, setTestMessage] = useState('');
  const [aiResponse, setAiResponse] = useState('');
  const [testingAI, setTestingAI] = useState(false);

  const totalSteps = 5;

  useEffect(() => {
    // Check if already onboarded
    const clinicId = localStorage.getItem('clinicId');
    const token = localStorage.getItem('token');
    if (clinicId && token) {
      // Could redirect to dashboard if already setup
    }
  }, []);

  const selectSpecialty = (specialtyId) => {
    setClinicData(prev => ({ ...prev, specialty: specialtyId }));
    // Pre-fill services based on specialty
    const templateServices = SPECIALTY_SERVICES[specialtyId] || [];
    setServices(templateServices.map((s, i) => ({
      id: `service_${i}`,
      ...s
    })));
  };

  const addService = () => {
    setServices([...services, {
      id: `service_${Date.now()}`,
      name: '',
      price: '',
      duration: 30
    }]);
  };

  const updateService = (id, field, value) => {
    setServices(services.map(s => 
      s.id === id ? { ...s, [field]: value } : s
    ));
  };

  const removeService = (id) => {
    setServices(services.filter(s => s.id !== id));
  };

  const saveStep1 = async () => {
    if (!clinicData.name || !clinicData.specialty || !clinicData.doctor_name) {
      setError('Por favor completa todos los campos requeridos');
      return false;
    }
    setError('');
    return true;
  };

  const saveStep2 = async () => {
    // Brand is optional
    return true;
  };

  const saveStep3 = async () => {
    if (services.length === 0) {
      setError('Agrega al menos un servicio');
      return false;
    }
    setError('');
    return true;
  };

  const saveStep4 = async () => {
    // Integrations are optional
    return true;
  };

  const connectWhatsApp = () => {
    // Open WhatsApp setup guide
    window.open('https://developers.facebook.com/docs/whatsapp/cloud-api/get-started', '_blank');
    setIntegrations(prev => ({ ...prev, whatsapp_connected: true }));
  };

  const connectCalendar = async () => {
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/auth/google/authorize/${clinicId}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      
      if (res.ok) {
        const data = await res.json();
        window.location.href = data.authorization_url;
      }
    } catch (err) {
      console.error('Error connecting calendar:', err);
    }
  };

  const testAI = async () => {
    if (!testMessage.trim()) return;
    
    setTestingAI(true);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/ai/preview`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          message: testMessage,
          session_id: `onboarding_${Date.now()}`,
          conversation_history: []
        })
      });
      
      if (res.ok) {
        const data = await res.json();
        setAiResponse(data.response);
      }
    } catch (err) {
      console.error('Error testing AI:', err);
      setAiResponse('Error al conectar con el asistente');
    }
    setTestingAI(false);
  };

  const finishOnboarding = async () => {
    setLoading(true);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');
      
      // Save clinic info
      await fetch(`${API_URL}/api/clinic/${clinicId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          name: clinicData.name,
          specialty: clinicData.specialty,
          doctor_name: clinicData.doctor_name,
          phone: clinicData.phone,
          email: clinicData.email,
          location: {
            address: clinicData.address,
            city: clinicData.city,
            state: clinicData.state
          }
        })
      });
      
      // Save training config with services
      await fetch(`${API_URL}/api/training/config`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          specialty: clinicData.specialty,
          doctor_name: clinicData.doctor_name,
          inventory: services.map(s => ({
            id: s.id,
            name: s.name,
            price: s.price,
            description: `Duración: ${s.duration} min`
          }))
        })
      });
      
      // Mark onboarding complete
      localStorage.setItem('onboarding_complete', 'true');
      
      navigate('/dashboard');
    } catch (err) {
      console.error('Error finishing onboarding:', err);
      setError('Error al guardar la configuración');
    }
    setLoading(false);
  };

  const nextStep = async () => {
    let canProceed = true;
    
    if (step === 1) canProceed = await saveStep1();
    if (step === 2) canProceed = await saveStep2();
    if (step === 3) canProceed = await saveStep3();
    if (step === 4) canProceed = await saveStep4();
    
    if (canProceed) {
      if (step === totalSteps) {
        finishOnboarding();
      } else {
        setStep(step + 1);
      }
    }
  };

  const prevStep = () => {
    if (step > 1) setStep(step - 1);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 flex items-center justify-center p-4">
      <Card className="w-full max-w-2xl bg-slate-800/50 border-slate-700">
        <CardHeader className="text-center">
          <div className="flex justify-center mb-4">
            <div className="w-16 h-16 rounded-full bg-gradient-to-r from-emerald-500 to-blue-500 flex items-center justify-center">
              <Sparkles className="w-8 h-8 text-white" />
            </div>
          </div>
          <CardTitle className="text-2xl text-white">Configura tu Clínica</CardTitle>
          <CardDescription className="text-gray-400">
            Paso {step} de {totalSteps} - Tu asistente IA estará listo en 5 minutos
          </CardDescription>
          
          {/* Progress bar */}
          <div className="flex gap-2 mt-4">
            {Array.from({ length: totalSteps }).map((_, i) => (
              <div
                key={i}
                className={`h-2 flex-1 rounded-full transition-colors ${
                  i < step ? 'bg-emerald-500' : 'bg-slate-700'
                }`}
              />
            ))}
          </div>
        </CardHeader>
        
        <CardContent className="space-y-6">
          {error && (
            <div className="p-3 bg-red-500/20 border border-red-500/50 rounded-lg text-red-400 text-sm">
              {error}
            </div>
          )}
          
          {/* Step 1: Basic Info */}
          {step === 1 && (
            <div className="space-y-4">
              <h3 className="text-lg font-medium text-white flex items-center gap-2">
                <Building2 className="w-5 h-5 text-emerald-500" />
                Información de la Clínica
              </h3>
              
              <div>
                <label className="text-sm text-gray-400 mb-1 block">Nombre de la clínica *</label>
                <Input
                  value={clinicData.name}
                  onChange={(e) => setClinicData(prev => ({ ...prev, name: e.target.value }))}
                  placeholder="Ej: Clínica Dental Sonrisas"
                  className="bg-slate-700 border-slate-600 text-white"
                />
              </div>
              
              <div>
                <label className="text-sm text-gray-400 mb-1 block">Nombre del doctor *</label>
                <Input
                  value={clinicData.doctor_name}
                  onChange={(e) => setClinicData(prev => ({ ...prev, doctor_name: e.target.value }))}
                  placeholder="Dr. Juan Pérez"
                  className="bg-slate-700 border-slate-600 text-white"
                />
              </div>
              
              <div>
                <label className="text-sm text-gray-400 mb-2 block">Especialidad *</label>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {SPECIALTIES.map((spec) => (
                    <button
                      key={spec.id}
                      onClick={() => selectSpecialty(spec.id)}
                      className={`p-3 rounded-lg border transition-all text-center ${
                        clinicData.specialty === spec.id
                          ? 'bg-emerald-500/20 border-emerald-500 text-emerald-400'
                          : 'bg-slate-700/50 border-slate-600 text-gray-300 hover:border-slate-500'
                      }`}
                    >
                      <span className="text-2xl block mb-1">{spec.icon}</span>
                      <span className="text-xs">{spec.name}</span>
                    </button>
                  ))}
                </div>
              </div>
              
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-sm text-gray-400 mb-1 block">Teléfono</label>
                  <Input
                    value={clinicData.phone}
                    onChange={(e) => setClinicData(prev => ({ ...prev, phone: e.target.value }))}
                    placeholder="55 1234 5678"
                    className="bg-slate-700 border-slate-600 text-white"
                  />
                </div>
                <div>
                  <label className="text-sm text-gray-400 mb-1 block">Email</label>
                  <Input
                    type="email"
                    value={clinicData.email}
                    onChange={(e) => setClinicData(prev => ({ ...prev, email: e.target.value }))}
                    placeholder="contacto@clinica.com"
                    className="bg-slate-700 border-slate-600 text-white"
                  />
                </div>
              </div>
              
              <div>
                <label className="text-sm text-gray-400 mb-1 block">Dirección</label>
                <Input
                  value={clinicData.address}
                  onChange={(e) => setClinicData(prev => ({ ...prev, address: e.target.value }))}
                  placeholder="Av. Principal 123, Col. Centro"
                  className="bg-slate-700 border-slate-600 text-white"
                />
              </div>
              
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-sm text-gray-400 mb-1 block">Ciudad</label>
                  <Input
                    value={clinicData.city}
                    onChange={(e) => setClinicData(prev => ({ ...prev, city: e.target.value }))}
                    placeholder="Ciudad de México"
                    className="bg-slate-700 border-slate-600 text-white"
                  />
                </div>
                <div>
                  <label className="text-sm text-gray-400 mb-1 block">Estado</label>
                  <Input
                    value={clinicData.state}
                    onChange={(e) => setClinicData(prev => ({ ...prev, state: e.target.value }))}
                    placeholder="CDMX"
                    className="bg-slate-700 border-slate-600 text-white"
                  />
                </div>
              </div>
            </div>
          )}
          
          {/* Step 2: Branding */}
          {step === 2 && (
            <div className="space-y-4">
              <h3 className="text-lg font-medium text-white flex items-center gap-2">
                <Palette className="w-5 h-5 text-emerald-500" />
                Personalización (Opcional)
              </h3>
              
              <p className="text-gray-400 text-sm">
                Puedes personalizar la apariencia de tu asistente. Este paso es opcional.
              </p>
              
              <div>
                <label className="text-sm text-gray-400 mb-1 block">Logo de la clínica</label>
                <div className="flex items-center gap-4">
                  <div className="w-20 h-20 rounded-lg bg-slate-700 border-2 border-dashed border-slate-600 flex items-center justify-center">
                    {brandData.logo_url ? (
                      <img src={brandData.logo_url} alt="Logo" className="w-full h-full object-contain rounded-lg" />
                    ) : (
                      <Upload className="w-8 h-8 text-slate-500" />
                    )}
                  </div>
                  <Button variant="outline" className="border-slate-600 text-gray-300">
                    Subir imagen
                  </Button>
                </div>
              </div>
              
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-sm text-gray-400 mb-1 block">Color principal</label>
                  <div className="flex items-center gap-2">
                    <input
                      type="color"
                      value={brandData.primary_color}
                      onChange={(e) => setBrandData(prev => ({ ...prev, primary_color: e.target.value }))}
                      className="w-10 h-10 rounded cursor-pointer"
                    />
                    <Input
                      value={brandData.primary_color}
                      onChange={(e) => setBrandData(prev => ({ ...prev, primary_color: e.target.value }))}
                      className="bg-slate-700 border-slate-600 text-white flex-1"
                    />
                  </div>
                </div>
                <div>
                  <label className="text-sm text-gray-400 mb-1 block">Color secundario</label>
                  <div className="flex items-center gap-2">
                    <input
                      type="color"
                      value={brandData.secondary_color}
                      onChange={(e) => setBrandData(prev => ({ ...prev, secondary_color: e.target.value }))}
                      className="w-10 h-10 rounded cursor-pointer"
                    />
                    <Input
                      value={brandData.secondary_color}
                      onChange={(e) => setBrandData(prev => ({ ...prev, secondary_color: e.target.value }))}
                      className="bg-slate-700 border-slate-600 text-white flex-1"
                    />
                  </div>
                </div>
              </div>
            </div>
          )}
          
          {/* Step 3: Services */}
          {step === 3 && (
            <div className="space-y-4">
              <h3 className="text-lg font-medium text-white flex items-center gap-2">
                <Stethoscope className="w-5 h-5 text-emerald-500" />
                Servicios y Precios
              </h3>
              
              <p className="text-gray-400 text-sm">
                Estos servicios aparecerán en el asistente IA para que pueda informar a los pacientes.
              </p>
              
              <div className="space-y-3 max-h-64 overflow-y-auto">
                {services.map((service) => (
                  <div key={service.id} className="flex items-center gap-2 p-3 bg-slate-700/50 rounded-lg">
                    <Input
                      value={service.name}
                      onChange={(e) => updateService(service.id, 'name', e.target.value)}
                      placeholder="Nombre del servicio"
                      className="bg-slate-600 border-slate-500 text-white flex-1"
                    />
                    <Input
                      value={service.price}
                      onChange={(e) => updateService(service.id, 'price', e.target.value)}
                      placeholder="$0,000"
                      className="bg-slate-600 border-slate-500 text-white w-32"
                    />
                    <Input
                      type="number"
                      value={service.duration}
                      onChange={(e) => updateService(service.id, 'duration', parseInt(e.target.value) || 30)}
                      className="bg-slate-600 border-slate-500 text-white w-20"
                    />
                    <span className="text-gray-500 text-sm">min</span>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => removeService(service.id)}
                      className="text-red-400 hover:text-red-300"
                    >
                      ×
                    </Button>
                  </div>
                ))}
              </div>
              
              <Button
                variant="outline"
                onClick={addService}
                className="w-full border-slate-600 text-gray-300 border-dashed"
              >
                + Agregar servicio
              </Button>
            </div>
          )}
          
          {/* Step 4: Integrations */}
          {step === 4 && (
            <div className="space-y-4">
              <h3 className="text-lg font-medium text-white flex items-center gap-2">
                <MessageSquare className="w-5 h-5 text-emerald-500" />
                Integraciones (Opcional)
              </h3>
              
              <p className="text-gray-400 text-sm">
                Conecta WhatsApp y Google Calendar para automatizar completamente. Puedes hacerlo después.
              </p>
              
              <div className="space-y-4">
                <div className={`p-4 rounded-lg border ${
                  integrations.whatsapp_connected 
                    ? 'bg-emerald-500/10 border-emerald-500/50' 
                    : 'bg-slate-700/50 border-slate-600'
                }`}>
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-full bg-green-500/20 flex items-center justify-center">
                        <MessageSquare className="w-5 h-5 text-green-500" />
                      </div>
                      <div>
                        <p className="text-white font-medium">WhatsApp Business</p>
                        <p className="text-gray-400 text-sm">Responde automáticamente a pacientes</p>
                      </div>
                    </div>
                    {integrations.whatsapp_connected ? (
                      <CheckCircle className="w-6 h-6 text-emerald-500" />
                    ) : (
                      <Button onClick={connectWhatsApp} size="sm" className="bg-green-600 hover:bg-green-700">
                        Conectar
                      </Button>
                    )}
                  </div>
                </div>
                
                <div className={`p-4 rounded-lg border ${
                  integrations.calendar_connected 
                    ? 'bg-emerald-500/10 border-emerald-500/50' 
                    : 'bg-slate-700/50 border-slate-600'
                }`}>
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-full bg-blue-500/20 flex items-center justify-center">
                        <Calendar className="w-5 h-5 text-blue-500" />
                      </div>
                      <div>
                        <p className="text-white font-medium">Google Calendar</p>
                        <p className="text-gray-400 text-sm">Sincroniza citas automáticamente</p>
                      </div>
                    </div>
                    {integrations.calendar_connected ? (
                      <CheckCircle className="w-6 h-6 text-emerald-500" />
                    ) : (
                      <Button onClick={connectCalendar} size="sm" className="bg-blue-600 hover:bg-blue-700">
                        Conectar
                      </Button>
                    )}
                  </div>
                </div>
              </div>
              
              <p className="text-gray-500 text-xs text-center">
                Puedes configurar las integraciones después desde el panel de control
              </p>
            </div>
          )}
          
          {/* Step 5: Test AI */}
          {step === 5 && (
            <div className="space-y-4">
              <h3 className="text-lg font-medium text-white flex items-center gap-2">
                <Bot className="w-5 h-5 text-emerald-500" />
                Prueba tu Asistente IA
              </h3>
              
              <p className="text-gray-400 text-sm">
                Tu asistente ya conoce tus servicios y precios. ¡Pruébalo!
              </p>
              
              <div className="bg-slate-700/50 rounded-lg p-4 space-y-4">
                <div className="flex gap-2">
                  <Input
                    value={testMessage}
                    onChange={(e) => setTestMessage(e.target.value)}
                    placeholder="Pregunta algo... Ej: ¿Cuánto cuesta el LASIK?"
                    className="bg-slate-600 border-slate-500 text-white flex-1"
                    onKeyPress={(e) => e.key === 'Enter' && testAI()}
                  />
                  <Button 
                    onClick={testAI} 
                    disabled={testingAI}
                    className="bg-emerald-600 hover:bg-emerald-700"
                  >
                    {testingAI ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Enviar'}
                  </Button>
                </div>
                
                {aiResponse && (
                  <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-4">
                    <div className="flex items-start gap-3">
                      <div className="w-8 h-8 rounded-full bg-emerald-500/20 flex items-center justify-center flex-shrink-0">
                        <Bot className="w-4 h-4 text-emerald-500" />
                      </div>
                      <p className="text-gray-200 text-sm">{aiResponse}</p>
                    </div>
                  </div>
                )}
                
                <div className="flex flex-wrap gap-2">
                  <span className="text-gray-500 text-xs">Sugerencias:</span>
                  {['¿Qué servicios tienen?', '¿Cuáles son los precios?', '¿Cuál es la dirección?'].map((q) => (
                    <button
                      key={q}
                      onClick={() => setTestMessage(q)}
                      className="text-xs px-2 py-1 bg-slate-600 rounded text-gray-300 hover:bg-slate-500"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
              
              <div className="bg-blue-500/10 border border-blue-500/30 rounded-lg p-4">
                <p className="text-blue-300 text-sm">
                  <strong>¡Listo!</strong> Tu asistente ya puede atender pacientes. 
                  Conecta WhatsApp para activar las respuestas automáticas.
                </p>
              </div>
            </div>
          )}
          
          {/* Navigation buttons */}
          <div className="flex justify-between pt-4">
            <Button
              variant="ghost"
              onClick={prevStep}
              disabled={step === 1}
              className="text-gray-400"
            >
              <ArrowLeft className="w-4 h-4 mr-2" />
              Anterior
            </Button>
            
            <Button
              onClick={nextStep}
              disabled={loading}
              className="bg-emerald-600 hover:bg-emerald-700"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : step === totalSteps ? (
                <>
                  <CheckCircle className="w-4 h-4 mr-2" />
                  Finalizar
                </>
              ) : (
                <>
                  Siguiente
                  <ArrowRight className="w-4 h-4 ml-2" />
                </>
              )}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
