import React, { useState, useEffect } from 'react';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { 
  Calendar, 
  MessageSquare, 
  Users, 
  Bell, 
  Clock,
  Plus,
  Check,
  X,
  LogOut,
  Loader2
} from 'lucide-react';
import axios from 'axios';
import { useNavigate } from 'react-router-dom';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const Dashboard = () => {
  const navigate = useNavigate();
  const [doctor, setDoctor] = useState(null);
  const [stats, setStats] = useState(null);
  const [appointments, setAppointments] = useState([]);
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('agenda');
  
  // New appointment form
  const [showNewAppointment, setShowNewAppointment] = useState(false);
  const [newAppointment, setNewAppointment] = useState({
    patient_name: '',
    patient_phone: '',
    appointment_date: '',
    reason: ''
  });

  useEffect(() => {
    const doctorId = localStorage.getItem('doctorId');
    if (!doctorId) {
      navigate('/login');
      return;
    }
    loadDashboardData(doctorId);
  }, [navigate]);

  const loadDashboardData = async (doctorId) => {
    try {
      const [doctorRes, statsRes, appointmentsRes, patientsRes] = await Promise.all([
        axios.get(`${API}/doctors/${doctorId}`),
        axios.get(`${API}/dashboard/${doctorId}`),
        axios.get(`${API}/appointments?doctor_id=${doctorId}`),
        axios.get(`${API}/patients?doctor_id=${doctorId}`)
      ]);

      setDoctor(doctorRes.data);
      setStats(statsRes.data);
      setAppointments(appointmentsRes.data);
      setPatients(patientsRes.data);
    } catch (error) {
      console.error('Error loading dashboard:', error);
      if (error.response?.status === 404) {
        localStorage.removeItem('doctorId');
        navigate('/login');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleCreateAppointment = async (e) => {
    e.preventDefault();
    const doctorId = localStorage.getItem('doctorId');
    
    try {
      await axios.post(`${API}/appointments`, {
        doctor_id: doctorId,
        ...newAppointment
      });
      
      setShowNewAppointment(false);
      setNewAppointment({ patient_name: '', patient_phone: '', appointment_date: '', reason: '' });
      loadDashboardData(doctorId);
    } catch (error) {
      console.error('Error creating appointment:', error);
    }
  };

  const handleUpdateAppointmentStatus = async (appointmentId, status) => {
    try {
      await axios.patch(`${API}/appointments/${appointmentId}`, { status });
      const doctorId = localStorage.getItem('doctorId');
      loadDashboardData(doctorId);
    } catch (error) {
      console.error('Error updating appointment:', error);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('doctorId');
    navigate('/');
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-[#0a0a0f] flex items-center justify-center">
        <Loader2 className="w-8 h-8 text-blue-500 animate-spin" />
      </div>
    );
  }

  const formatDate = (dateString) => {
    const date = new Date(dateString);
    return date.toLocaleDateString('es-ES', { 
      weekday: 'short', 
      day: 'numeric', 
      month: 'short',
      hour: '2-digit',
      minute: '2-digit'
    });
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'confirmed': return 'text-green-400 bg-green-400/10';
      case 'pending': return 'text-yellow-400 bg-yellow-400/10';
      case 'cancelled': return 'text-red-400 bg-red-400/10';
      case 'completed': return 'text-blue-400 bg-blue-400/10';
      default: return 'text-gray-400 bg-gray-400/10';
    }
  };

  const getStatusLabel = (status) => {
    switch (status) {
      case 'confirmed': return 'Confirmada';
      case 'pending': return 'Pendiente';
      case 'cancelled': return 'Cancelada';
      case 'completed': return 'Completada';
      default: return status;
    }
  };

  return (
    <div className="min-h-screen bg-[#0a0a0f]">
      {/* Header */}
      <header className="bg-[#0a0a0f]/80 backdrop-blur-xl border-b border-white/5 sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 bg-gradient-to-br from-blue-500 to-cyan-600 rounded-lg flex items-center justify-center">
                <span className="text-white font-bold text-sm">AI</span>
              </div>
              <span className="text-white font-semibold text-lg">AI Med Planner</span>
            </div>
            <div className="flex items-center gap-4">
              <span className="text-gray-400 text-sm hidden sm:block">
                {doctor?.name} - {doctor?.specialty}
              </span>
              <Button 
                variant="ghost" 
                size="sm"
                onClick={handleLogout}
                className="text-gray-400 hover:text-white"
              >
                <LogOut className="w-4 h-4" />
              </Button>
            </div>
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
          <div className="bg-white/5 border border-white/10 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-blue-500/20 rounded-lg flex items-center justify-center">
                <Calendar className="w-5 h-5 text-blue-400" />
              </div>
              <div>
                <p className="text-2xl font-bold text-white">{stats?.appointments_today || 0}</p>
                <p className="text-gray-500 text-xs">Citas hoy</p>
              </div>
            </div>
          </div>
          <div className="bg-white/5 border border-white/10 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-cyan-500/20 rounded-lg flex items-center justify-center">
                <MessageSquare className="w-5 h-5 text-cyan-400" />
              </div>
              <div>
                <p className="text-2xl font-bold text-white">{stats?.pending_messages || 0}</p>
                <p className="text-gray-500 text-xs">Mensajes</p>
              </div>
            </div>
          </div>
          <div className="bg-white/5 border border-white/10 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-green-500/20 rounded-lg flex items-center justify-center">
                <Users className="w-5 h-5 text-green-400" />
              </div>
              <div>
                <p className="text-2xl font-bold text-white">{stats?.new_patients_month || 0}</p>
                <p className="text-gray-500 text-xs">Nuevos este mes</p>
              </div>
            </div>
          </div>
          <div className="bg-white/5 border border-white/10 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-purple-500/20 rounded-lg flex items-center justify-center">
                <Users className="w-5 h-5 text-purple-400" />
              </div>
              <div>
                <p className="text-2xl font-bold text-white">{stats?.total_patients || 0}</p>
                <p className="text-gray-500 text-xs">Total pacientes</p>
              </div>
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex gap-4 mb-6">
          <Button 
            variant={activeTab === 'agenda' ? 'default' : 'ghost'}
            onClick={() => setActiveTab('agenda')}
            className={activeTab === 'agenda' ? 'bg-blue-600 text-white' : 'text-gray-400'}
          >
            <Calendar className="w-4 h-4 mr-2" />
            Agenda
          </Button>
          <Button 
            variant={activeTab === 'patients' ? 'default' : 'ghost'}
            onClick={() => setActiveTab('patients')}
            className={activeTab === 'patients' ? 'bg-blue-600 text-white' : 'text-gray-400'}
          >
            <Users className="w-4 h-4 mr-2" />
            Pacientes
          </Button>
        </div>

        {/* Content */}
        {activeTab === 'agenda' && (
          <div className="bg-white/5 border border-white/10 rounded-xl p-6">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-semibold text-white">Próximas Citas</h2>
              <Button 
                onClick={() => setShowNewAppointment(true)}
                className="bg-blue-600 hover:bg-blue-700 text-white"
              >
                <Plus className="w-4 h-4 mr-2" />
                Nueva Cita
              </Button>
            </div>

            {/* New Appointment Form */}
            {showNewAppointment && (
              <form onSubmit={handleCreateAppointment} className="bg-white/5 rounded-lg p-4 mb-6 space-y-4">
                <div className="grid md:grid-cols-2 gap-4">
                  <Input
                    placeholder="Nombre del paciente *"
                    value={newAppointment.patient_name}
                    onChange={(e) => setNewAppointment({...newAppointment, patient_name: e.target.value})}
                    required
                    className="bg-white/5 border-white/10 text-white"
                  />
                  <Input
                    placeholder="Teléfono *"
                    value={newAppointment.patient_phone}
                    onChange={(e) => setNewAppointment({...newAppointment, patient_phone: e.target.value})}
                    required
                    className="bg-white/5 border-white/10 text-white"
                  />
                </div>
                <div className="grid md:grid-cols-2 gap-4">
                  <Input
                    type="datetime-local"
                    value={newAppointment.appointment_date}
                    onChange={(e) => setNewAppointment({...newAppointment, appointment_date: e.target.value})}
                    required
                    className="bg-white/5 border-white/10 text-white"
                  />
                  <Input
                    placeholder="Motivo de la cita *"
                    value={newAppointment.reason}
                    onChange={(e) => setNewAppointment({...newAppointment, reason: e.target.value})}
                    required
                    className="bg-white/5 border-white/10 text-white"
                  />
                </div>
                <div className="flex gap-2">
                  <Button type="submit" className="bg-blue-600 hover:bg-blue-700 text-white">
                    Crear Cita
                  </Button>
                  <Button 
                    type="button" 
                    variant="ghost" 
                    onClick={() => setShowNewAppointment(false)}
                    className="text-gray-400"
                  >
                    Cancelar
                  </Button>
                </div>
              </form>
            )}

            {/* Appointments List */}
            <div className="space-y-3">
              {appointments.length === 0 ? (
                <p className="text-gray-500 text-center py-8">No hay citas programadas</p>
              ) : (
                appointments.map((apt) => (
                  <div key={apt.id} className="flex items-center justify-between p-4 bg-white/5 rounded-lg hover:bg-white/10 transition-colors">
                    <div className="flex items-center gap-4">
                      <div className="w-12 h-12 bg-gradient-to-br from-blue-500 to-cyan-600 rounded-full flex items-center justify-center">
                        <Clock className="w-6 h-6 text-white" />
                      </div>
                      <div>
                        <p className="text-white font-medium">{apt.patient_name}</p>
                        <p className="text-gray-500 text-sm">{apt.reason}</p>
                        <p className="text-gray-400 text-xs">{formatDate(apt.appointment_date)}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className={`px-3 py-1 rounded-full text-xs ${getStatusColor(apt.status)}`}>
                        {getStatusLabel(apt.status)}
                      </span>
                      {apt.status === 'pending' && (
                        <div className="flex gap-1">
                          <Button 
                            size="sm" 
                            variant="ghost"
                            onClick={() => handleUpdateAppointmentStatus(apt.id, 'confirmed')}
                            className="text-green-400 hover:text-green-300 hover:bg-green-400/10"
                          >
                            <Check className="w-4 h-4" />
                          </Button>
                          <Button 
                            size="sm" 
                            variant="ghost"
                            onClick={() => handleUpdateAppointmentStatus(apt.id, 'cancelled')}
                            className="text-red-400 hover:text-red-300 hover:bg-red-400/10"
                          >
                            <X className="w-4 h-4" />
                          </Button>
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {activeTab === 'patients' && (
          <div className="bg-white/5 border border-white/10 rounded-xl p-6">
            <h2 className="text-xl font-semibold text-white mb-6">Mis Pacientes</h2>
            <div className="space-y-3">
              {patients.length === 0 ? (
                <p className="text-gray-500 text-center py-8">No hay pacientes registrados</p>
              ) : (
                patients.map((patient) => (
                  <div key={patient.id} className="flex items-center justify-between p-4 bg-white/5 rounded-lg hover:bg-white/10 transition-colors">
                    <div className="flex items-center gap-4">
                      <div className="w-12 h-12 bg-gradient-to-br from-green-500 to-emerald-600 rounded-full flex items-center justify-center">
                        <span className="text-white font-semibold">
                          {patient.name.split(' ').map(n => n[0]).join('').slice(0, 2)}
                        </span>
                      </div>
                      <div>
                        <p className="text-white font-medium">{patient.name}</p>
                        <p className="text-gray-500 text-sm">{patient.email}</p>
                        <p className="text-gray-400 text-xs">{patient.phone}</p>
                      </div>
                    </div>
                    {patient.notes && (
                      <p className="text-gray-500 text-sm max-w-xs truncate">{patient.notes}</p>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default Dashboard;
