import React from 'react';
import { 
  MessageSquare, 
  Mail,
  Phone
} from 'lucide-react';

const Footer = () => {
  return (
    <footer className="relative bg-[#050508] border-t border-white/5">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-8 mb-12">
          {/* Brand */}
          <div className="col-span-2 md:col-span-1">
            <div className="flex items-center gap-2 mb-4">
              <div className="w-8 h-8 bg-gradient-to-br from-blue-500 to-cyan-600 rounded-lg flex items-center justify-center">
                <span className="text-white font-bold text-sm">AI</span>
              </div>
              <span className="text-white font-semibold text-lg">AI Med Planner</span>
            </div>
            <p className="text-gray-500 text-sm mb-4">
              Automatiza la gestión de tu consultorio médico con inteligencia artificial
            </p>
          </div>

          {/* Product Links */}
          <div>
            <h4 className="text-white font-semibold mb-4">Producto</h4>
            <ul className="space-y-2">
              <li><a href="#features" className="text-gray-500 hover:text-white transition-colors text-sm">Características</a></li>
              <li><a href="#pricing" className="text-gray-500 hover:text-white transition-colors text-sm">Precios</a></li>
              <li><a href="#" className="text-gray-500 hover:text-white transition-colors text-sm">Integraciones</a></li>
            </ul>
          </div>

          {/* Company Links */}
          <div>
            <h4 className="text-white font-semibold mb-4">Compañía</h4>
            <ul className="space-y-2">
              <li><a href="#" className="text-gray-500 hover:text-white transition-colors text-sm">Sobre nosotros</a></li>
              <li><a href="#" className="text-gray-500 hover:text-white transition-colors text-sm">Blog</a></li>
              <li><a href="#" className="text-gray-500 hover:text-white transition-colors text-sm">Contacto</a></li>
            </ul>
          </div>

          {/* Legal Links */}
          <div>
            <h4 className="text-white font-semibold mb-4">Legal</h4>
            <ul className="space-y-2">
              <li><a href="#" className="text-gray-500 hover:text-white transition-colors text-sm">Términos de servicio</a></li>
              <li><a href="#" className="text-gray-500 hover:text-white transition-colors text-sm">Política de privacidad</a></li>
            </ul>
          </div>
        </div>

        {/* Bottom */}
        <div className="pt-8 border-t border-white/5">
          <div className="flex flex-col md:flex-row justify-between items-center gap-4">
            <p className="text-gray-500 text-sm">
              © {new Date().getFullYear()} AI Med Planner. Todos los derechos reservados.
            </p>
            <div className="flex items-center gap-2 text-gray-500 text-sm">
              <Mail className="w-4 h-4" />
              <span>contacto@aimedplanner.com</span>
            </div>
          </div>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
