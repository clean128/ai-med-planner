import React, { useState } from 'react';
import { Menu, X } from 'lucide-react';
import { Button } from './ui/button';
import { Link, useNavigate } from 'react-router-dom';

const Navbar = () => {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const navigate = useNavigate();

  return (
    <nav className="fixed top-0 left-0 right-0 z-50 bg-[#0a0a0f]/80 backdrop-blur-xl border-b border-white/5">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Logo */}
          <Link to="/" className="flex items-center gap-2">
            <div className="w-8 h-8 bg-gradient-to-br from-blue-500 to-cyan-600 rounded-lg flex items-center justify-center">
              <span className="text-white font-bold text-sm">AI</span>
            </div>
            <span className="text-white font-semibold text-lg">AI Med Planner</span>
          </Link>

          {/* Desktop Navigation */}
          <div className="hidden md:flex items-center gap-8">
            <a 
              href="#features" 
              className="text-gray-400 hover:text-white transition-colors text-sm"
            >
              Características
            </a>
            <a 
              href="#pricing" 
              className="text-gray-400 hover:text-white transition-colors text-sm"
            >
              Precios
            </a>
            <Button 
              variant="ghost" 
              className="text-gray-400 hover:text-white hover:bg-white/5"
              onClick={() => navigate('/login')}
            >
              Iniciar Sesión
            </Button>
            <Button 
              className="bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 text-white px-6"
              onClick={() => navigate('/login')}
            >
              Comenzar Gratis
            </Button>
          </div>

          {/* Mobile Menu Button */}
          <button 
            className="md:hidden text-white p-2"
            onClick={() => setIsMenuOpen(!isMenuOpen)}
          >
            {isMenuOpen ? <X size={24} /> : <Menu size={24} />}
          </button>
        </div>
      </div>

      {/* Mobile Menu */}
      {isMenuOpen && (
        <div className="md:hidden bg-[#0a0a0f]/95 backdrop-blur-xl border-t border-white/5">
          <div className="px-4 py-4 space-y-4">
            <a 
              href="#features" 
              className="block text-gray-400 hover:text-white transition-colors"
            >
              Características
            </a>
            <a 
              href="#pricing" 
              className="block text-gray-400 hover:text-white transition-colors"
            >
              Precios
            </a>
            <Button 
              variant="ghost" 
              className="w-full text-gray-400 hover:text-white hover:bg-white/5 justify-start"
              onClick={() => navigate('/login')}
            >
              Iniciar Sesión
            </Button>
            <Button 
              className="w-full bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 text-white"
              onClick={() => navigate('/login')}
            >
              Comenzar Gratis
            </Button>
          </div>
        </div>
      )}
    </nav>
  );
};

export default Navbar;
