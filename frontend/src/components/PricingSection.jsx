import React from 'react';
import { Button } from './ui/button';
import { Check, Star } from 'lucide-react';

const pricingPlans = [
  {
    id: 'starter',
    name: 'Inicial',
    price: 0,
    currency: 'USD',
    description: 'Para probar la plataforma',
    features: [
      'Hasta 20 citas/mes',
      'Respuestas automáticas básicas',
      'Panel de control',
      '1 usuario',
    ],
    highlighted: false,
  },
  {
    id: 'professional',
    name: 'Profesional',
    price: 49,
    currency: 'USD',
    description: 'Para consultorios individuales',
    features: [
      'Citas ilimitadas',
      'Recordatorios por WhatsApp',
      'IA para respuestas',
      'Historial de pacientes',
      'Soporte por email',
    ],
    highlighted: true,
  },
  {
    id: 'clinic',
    name: 'Clínica',
    price: 149,
    currency: 'USD',
    description: 'Para clínicas y centros médicos',
    features: [
      'Todo en Profesional',
      'Múltiples doctores',
      'Múltiples especialidades',
      'Reportes avanzados',
      'API para integraciones',
      'Soporte prioritario',
    ],
    highlighted: false,
  },
];

const PricingCard = ({ plan }) => {
  const isHighlighted = plan.highlighted;

  return (
    <div 
      className={`relative flex flex-col p-8 rounded-2xl transition-all duration-300 hover:scale-105 ${
        isHighlighted 
          ? 'bg-gradient-to-b from-blue-900/50 to-cyan-900/30 border-2 border-blue-500 shadow-lg shadow-blue-500/20' 
          : 'bg-white/5 border border-white/10 hover:border-white/20'
      }`}
    >
      {isHighlighted && (
        <div className="absolute -top-4 left-1/2 -translate-x-1/2 px-4 py-1 bg-gradient-to-r from-blue-500 to-cyan-500 rounded-full">
          <span className="text-white text-xs font-medium flex items-center gap-1">
            <Star className="w-3 h-3" /> Más popular
          </span>
        </div>
      )}

      <div className="text-center mb-6">
        <h3 className={`text-xl font-semibold mb-2 ${isHighlighted ? 'text-blue-300' : 'text-gray-300'}`}>
          {plan.name}
        </h3>
        <div className="flex items-baseline justify-center gap-1">
          <span className="text-gray-400 text-lg">$</span>
          <span className="text-5xl font-bold text-white">{plan.price}</span>
          <span className="text-gray-400 text-sm">/mes</span>
        </div>
        <p className="text-gray-500 text-sm mt-2">{plan.description}</p>
      </div>

      <ul className="space-y-3 mb-8 flex-1">
        {plan.features.map((feature, index) => (
          <li key={index} className="flex items-start gap-3">
            <Check className={`w-5 h-5 mt-0.5 flex-shrink-0 ${isHighlighted ? 'text-blue-400' : 'text-green-400'}`} />
            <span className="text-gray-300 text-sm">{feature}</span>
          </li>
        ))}
      </ul>

      <Button 
        className={`w-full py-6 ${
          isHighlighted 
            ? 'bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 text-white' 
            : 'bg-white/10 hover:bg-white/20 text-white'
        }`}
      >
        {plan.price === 0 ? 'Comenzar gratis' : 'Elegir plan'}
      </Button>
    </div>
  );
};

const PricingSection = () => {
  return (
    <section id="pricing" className="relative py-20 bg-[#0a0a0f]">
      <div className="absolute inset-0">
        <div className="absolute top-0 left-1/4 w-96 h-96 bg-blue-600/10 rounded-full blur-[120px]" />
        <div className="absolute bottom-0 right-1/4 w-96 h-96 bg-cyan-600/10 rounded-full blur-[120px]" />
      </div>

      <div className="relative z-10 max-w-6xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center mb-16">
          <h2 className="text-3xl sm:text-4xl font-bold text-white mb-4">
            Planes simples y transparentes
          </h2>
          <p className="text-gray-400 text-lg">
            Sin contratos a largo plazo. Cancela cuando quieras.
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-8">
          {pricingPlans.map((plan) => (
            <PricingCard key={plan.id} plan={plan} />
          ))}
        </div>

        <p className="text-center text-gray-500 text-sm mt-8">
          Todos los precios en USD. Facturación mensual.
        </p>
      </div>
    </section>
  );
};

export default PricingSection;
