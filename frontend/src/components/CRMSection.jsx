import React from 'react';
import { 
  Calendar, 
  Clock, 
  MessageSquare, 
  Bell, 
  Users,
  FileText,
  Globe,
  Smartphone
} from 'lucide-react';

const CRMSection = () => {
  return (
    <section className="relative py-20 bg-[#0a0a0f]">
      <div className="absolute inset-0">
        <div className="absolute top-1/2 left-1/4 w-96 h-96 bg-blue-600/10 rounded-full blur-[120px]" />
        <div className="absolute bottom-0 right-1/4 w-96 h-96 bg-cyan-600/10 rounded-full blur-[120px]" />
      </div>

      <div className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        {/* Header */}
        <div className="text-center mb-16">
          <h2 className="text-3xl sm:text-4xl lg:text-5xl font-bold text-white mb-6">
            Panel de control completo
          </h2>
          <p className="text-gray-400 text-lg max-w-3xl mx-auto">
            Visualiza todas las citas, conversaciones y métricas de tu consultorio en un solo lugar
          </p>
        </div>

        {/* Dashboard Mockup */}
        <div className="relative max-w-5xl mx-auto mb-20">
          <div className="absolute inset-0 bg-gradient-to-r from-blue-500/20 to-cyan-500/20 blur-[60px] rounded-3xl" />
          <div className="relative bg-gradient-to-br from-gray-800/60 to-gray-900/60 border border-white/10 rounded-3xl p-4 backdrop-blur-sm overflow-hidden">
            {/* Browser Bar */}
            <div className="flex items-center gap-2 mb-4">
              <div className="flex gap-1.5">
                <div className="w-3 h-3 bg-red-500 rounded-full" />
                <div className="w-3 h-3 bg-yellow-500 rounded-full" />
                <div className="w-3 h-3 bg-green-500 rounded-full" />
              </div>
              <div className="flex-1 bg-white/5 rounded-lg py-2 px-4 text-center">
                <span className="text-gray-400 text-sm">app.aimedplanner.com/dashboard</span>
              </div>
            </div>

            {/* Dashboard Content */}
            <div className="grid grid-cols-12 gap-4">
              {/* Sidebar */}
              <div className="col-span-3 bg-white/5 rounded-xl p-4 space-y-3">
                <div className="flex items-center gap-2 text-white text-sm font-medium">
                  <Calendar className="w-4 h-4 text-blue-400" />
                  <span>Agenda</span>
                </div>
                <div className="flex items-center gap-2 text-gray-400 text-sm">
                  <MessageSquare className="w-4 h-4" />
                  <span>Mensajes</span>
                </div>
                <div className="flex items-center gap-2 text-gray-400 text-sm">
                  <Users className="w-4 h-4" />
                  <span>Pacientes</span>
                </div>
                <div className="flex items-center gap-2 text-gray-400 text-sm">
                  <Bell className="w-4 h-4" />
                  <span>Notificaciones</span>
                </div>
              </div>

              {/* Main Content */}
              <div className="col-span-9 space-y-4">
                {/* Stats Row */}
                <div className="grid grid-cols-3 gap-3">
                  <div className="bg-white/5 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-1">Citas hoy</p>
                    <p className="text-white text-2xl font-bold">8</p>
                  </div>
                  <div className="bg-white/5 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-1">Mensajes</p>
                    <p className="text-white text-2xl font-bold">24</p>
                  </div>
                  <div className="bg-white/5 rounded-xl p-4">
                    <p className="text-gray-400 text-xs mb-1">Pacientes nuevos</p>
                    <p className="text-white text-2xl font-bold">3</p>
                  </div>
                </div>

                {/* Appointments List */}
                <div className="bg-white/5 rounded-xl p-4">
                  <h4 className="text-white text-sm font-medium mb-3">Próximas citas</h4>
                  <div className="space-y-2">
                    {[{ time: '10:00', name: 'Consulta General' }, { time: '11:30', name: 'Seguimiento' }, { time: '14:00', name: 'Primera vez' }].map((apt, i) => (
                      <div key={i} className="flex items-center gap-3 p-3 bg-white/5 rounded-lg">
                        <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-cyan-600 rounded-full flex items-center justify-center">
                          <Clock className="w-5 h-5 text-white" />
                        </div>
                        <div className="flex-1">
                          <p className="text-white text-sm">{apt.name}</p>
                          <p className="text-gray-500 text-xs">{apt.time} AM</p>
                        </div>
                        <div className="text-blue-400 text-xs">Confirmada</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Benefits Grid */}
        <div className="grid md:grid-cols-4 gap-6">
          {[
            { icon: Calendar, label: 'Gestión de citas' },
            { icon: Globe, label: 'Multi-idioma' },
            { icon: Smartphone, label: 'WhatsApp integrado' },
            { icon: FileText, label: 'Historial completo' },
          ].map((item, index) => (
            <div 
              key={index}
              className="bg-white/5 border border-white/10 rounded-xl p-4 text-center hover:border-blue-500/50 transition-all duration-300 hover:bg-white/10"
            >
              <item.icon className="w-6 h-6 text-blue-400 mx-auto mb-2" />
              <p className="text-gray-300 text-sm">{item.label}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

export default CRMSection;
