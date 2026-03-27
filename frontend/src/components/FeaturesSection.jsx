import React from 'react';
import { Button } from './ui/button';
import { 
  Calendar, 
  MessageSquare, 
  Bell, 
  Clock, 
  Users, 
  FileText,
  Smartphone,
  Shield,
  Zap
} from 'lucide-react';

const FeatureCard = ({ icon: Icon, title, description, imageSide = 'right' }) => {
  return (
    <div className={`grid lg:grid-cols-2 gap-8 lg:gap-16 items-center py-16 ${imageSide === 'left' ? 'lg:flex-row-reverse' : ''}`}>
      <div className={`${imageSide === 'left' ? 'lg:order-2' : ''}`}>
        <div className="space-y-4">
          <h3 className="text-2xl sm:text-3xl font-bold text-white">{title}</h3>
          <p className="text-gray-400 text-lg leading-relaxed">{description}</p>
        </div>
      </div>
      <div className={`${imageSide === 'left' ? 'lg:order-1' : ''}`}>
        <div className="relative">
          <div className="absolute inset-0 bg-gradient-to-r from-blue-500/20 to-cyan-500/20 blur-[40px] rounded-3xl" />
          <div className="relative bg-gradient-to-br from-gray-800/50 to-gray-900/50 border border-white/10 rounded-3xl p-6 backdrop-blur-sm">
            <div className="w-full aspect-video bg-gradient-to-br from-blue-900/30 to-cyan-900/30 rounded-2xl flex items-center justify-center">
              <Icon className="w-16 h-16 text-blue-400" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const FeaturesSection = () => {
  return (
    <section id="features" className="relative py-20 bg-[#0a0a0f]">
      {/* Background */}
      <div className="absolute inset-0">
        <div className="absolute top-1/3 right-0 w-96 h-96 bg-blue-600/10 rounded-full blur-[120px]" />
        <div className="absolute bottom-1/3 left-0 w-96 h-96 bg-cyan-600/10 rounded-full blur-[120px]" />
      </div>

      <div className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        {/* Section Header */}
        <div className="text-center mb-16">
          <h2 className="text-3xl sm:text-4xl font-bold text-white mb-4">
            Todo lo que necesitas para{' '}
            <span className="bg-gradient-to-r from-blue-400 to-cyan-400 bg-clip-text text-transparent">
              gestionar tu consultorio
            </span>
          </h2>
          <p className="text-gray-400 text-lg max-w-2xl mx-auto">
            Herramientas inteligentes diseñadas para profesionales de la salud
          </p>
        </div>

        {/* Feature 1: Agenda */}
        <FeatureCard
          icon={Calendar}
          title="Agenda inteligente con IA"
          description="El asistente gestiona tu calendario automáticamente. Los pacientes pueden agendar citas 24/7 sin que tengas que intervenir."
          imageSide="right"
        />

        {/* Feature 2: Recordatorios */}
        <FeatureCard
          icon={Bell}
          title="Recordatorios automáticos"
          description="Reduce las inasistencias con recordatorios automáticos por WhatsApp. Los pacientes reciben confirmaciones y recordatorios de sus citas."
          imageSide="left"
        />

        {/* Feature 3: Respuestas */}
        <FeatureCard
          icon={MessageSquare}
          title="Respuestas automáticas 24/7"
          description="La IA responde consultas frecuentes de tus pacientes: horarios, ubicación, preparación para estudios, y más. Siempre disponible."
          imageSide="right"
        />

        {/* Main Feature */}
        <div className="py-20">
          <div className="text-center mb-12">
            <h2 className="text-3xl sm:text-4xl lg:text-5xl font-bold text-white mb-4">
              Centraliza la gestión
            </h2>
            <h3 className="text-2xl sm:text-3xl font-semibold bg-gradient-to-r from-blue-400 to-cyan-400 bg-clip-text text-transparent mb-6">
              de tu práctica médica
            </h3>
            <p className="text-gray-400 text-lg max-w-3xl mx-auto">
              Un solo lugar para gestionar citas, pacientes, comunicaciones y tu agenda profesional
            </p>
          </div>
        </div>

        {/* Feature Grid */}
        <div className="grid md:grid-cols-3 gap-8 mb-20">
          <div className="bg-white/5 border border-white/10 rounded-2xl p-6 hover:border-blue-500/30 transition-all">
            <Clock className="w-10 h-10 text-blue-400 mb-4" />
            <h4 className="text-white font-semibold text-lg mb-2">Ahorra tiempo</h4>
            <p className="text-gray-400 text-sm">Reduce hasta 80% el tiempo en tareas administrativas</p>
          </div>
          <div className="bg-white/5 border border-white/10 rounded-2xl p-6 hover:border-blue-500/30 transition-all">
            <Users className="w-10 h-10 text-cyan-400 mb-4" />
            <h4 className="text-white font-semibold text-lg mb-2">Más pacientes</h4>
            <p className="text-gray-400 text-sm">Aumenta la capacidad de atención sin contratar personal</p>
          </div>
          <div className="bg-white/5 border border-white/10 rounded-2xl p-6 hover:border-blue-500/30 transition-all">
            <Shield className="w-10 h-10 text-blue-400 mb-4" />
            <h4 className="text-white font-semibold text-lg mb-2">Datos seguros</h4>
            <p className="text-gray-400 text-sm">Cumplimiento con normativas de protección de datos médicos</p>
          </div>
        </div>

        {/* Feature 4: WhatsApp */}
        <FeatureCard
          icon={Smartphone}
          title="Integración con WhatsApp"
          description="Conecta tu cuenta de WhatsApp Business. Los pacientes se comunican por el canal que ya conocen y usan diariamente."
          imageSide="left"
        />

        {/* Feature 5: Historial */}
        <FeatureCard
          icon={FileText}
          title="Historial de conversaciones"
          description="Todas las interacciones quedan registradas. Revisa el historial de comunicación con cada paciente cuando lo necesites."
          imageSide="right"
        />
      </div>
    </section>
  );
};

export default FeaturesSection;
