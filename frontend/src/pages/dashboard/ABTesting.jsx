import React, { useState, useEffect } from 'react';
import DashboardLayout from '../../components/DashboardLayout';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { useTheme } from '../../context/ThemeContext';
import {
  FlaskConical,
  Plus,
  Trash2,
  ToggleLeft,
  ToggleRight,
  Trophy,
  BarChart3,
  MessageSquare,
  Loader2,
  CheckCircle,
  XCircle
} from 'lucide-react';

const API_URL = process.env.REACT_APP_BACKEND_URL;

export default function ABTesting() {
  const [tests, setTests] = useState([]);
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [newTest, setNewTest] = useState({
    message_type: 'day0_initial',
    variant_a: '',
    variant_b: ''
  });
  const [creating, setCreating] = useState(false);
  const [message, setMessage] = useState({ type: '', text: '' });
  const { theme } = useTheme();

  const cardBg = theme === 'dark' ? 'bg-slate-800/50 border-slate-700' : 'bg-white border-gray-200';
  const textPrimary = theme === 'dark' ? 'text-white' : 'text-gray-900';
  const textSecondary = theme === 'dark' ? 'text-gray-300' : 'text-gray-600';
  const textMuted = theme === 'dark' ? 'text-gray-400' : 'text-gray-500';
  const inputBg = theme === 'dark' ? 'bg-slate-700 border-slate-600 text-white' : 'bg-white border-gray-300 text-gray-900';

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');

      // Load tests and results in parallel
      const [testsRes, resultsRes] = await Promise.all([
        fetch(`${API_URL}/api/clinic/${clinicId}/ab-tests`, {
          headers: { Authorization: `Bearer ${token}` }
        }),
        fetch(`${API_URL}/api/clinic/${clinicId}/ab-tests/results`, {
          headers: { Authorization: `Bearer ${token}` }
        })
      ]);

      if (testsRes.ok) {
        const data = await testsRes.json();
        setTests(data.tests || []);
      }

      if (resultsRes.ok) {
        const data = await resultsRes.json();
        setResults(data.results || []);
      }
    } catch (err) {
      console.error('Error loading data:', err);
    }
    setLoading(false);
  };

  const createTest = async () => {
    if (!newTest.variant_a || !newTest.variant_b) {
      setMessage({ type: 'error', text: 'Debes ingresar ambas variantes' });
      return;
    }

    setCreating(true);
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');

      const res = await fetch(
        `${API_URL}/api/clinic/${clinicId}/ab-tests?message_type=${newTest.message_type}&variant_a=${encodeURIComponent(newTest.variant_a)}&variant_b=${encodeURIComponent(newTest.variant_b)}`,
        {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` }
        }
      );

      if (res.ok) {
        setMessage({ type: 'success', text: '✅ Test A/B creado exitosamente' });
        setShowCreate(false);
        setNewTest({ message_type: 'day0_initial', variant_a: '', variant_b: '' });
        loadData();
      } else {
        setMessage({ type: 'error', text: 'Error al crear el test' });
      }
    } catch (err) {
      setMessage({ type: 'error', text: 'Error al crear el test' });
    }
    setCreating(false);
    setTimeout(() => setMessage({ type: '', text: '' }), 3000);
  };

  const toggleTest = async (testId) => {
    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');

      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/ab-tests/${testId}/toggle`, {
        method: 'PATCH',
        headers: { Authorization: `Bearer ${token}` }
      });

      if (res.ok) {
        loadData();
      }
    } catch (err) {
      console.error('Error toggling test:', err);
    }
  };

  const deleteTest = async (testId) => {
    if (!window.confirm('¿Eliminar este test A/B?')) return;

    try {
      const clinicId = localStorage.getItem('clinicId');
      const token = localStorage.getItem('token');

      const res = await fetch(`${API_URL}/api/clinic/${clinicId}/ab-tests/${testId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` }
      });

      if (res.ok) {
        setMessage({ type: 'success', text: '✅ Test eliminado' });
        loadData();
      }
    } catch (err) {
      console.error('Error deleting test:', err);
    }
    setTimeout(() => setMessage({ type: '', text: '' }), 3000);
  };

  const messageTypeLabels = {
    'day0_initial': 'Día 0 - Mensaje Inicial',
    'day0_reminder': 'Día 0 - Recordatorio',
    'day3_warm': 'Día 3 - Seguimiento',
    'day7_final': 'Día 7 - Mensaje Final'
  };

  return (
    <DashboardLayout>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className={`text-2xl font-bold ${textPrimary}`}>
              <FlaskConical className="w-7 h-7 inline-block mr-2 text-purple-500" />
              A/B Testing
            </h1>
            <p className={textSecondary}>Prueba diferentes mensajes para optimizar conversiones</p>
          </div>
          <Button onClick={() => setShowCreate(true)} className="bg-purple-600 hover:bg-purple-700">
            <Plus className="w-4 h-4 mr-2" />
            Nuevo Test
          </Button>
        </div>

        {/* Message */}
        {message.text && (
          <div className={`p-4 rounded-lg ${message.type === 'success' ? 'bg-green-500/20 text-green-400 border border-green-500/30' : 'bg-red-500/20 text-red-400 border border-red-500/30'}`}>
            {message.text}
          </div>
        )}

        {/* Create Test Modal */}
        {showCreate && (
          <Card className={cardBg}>
            <CardHeader>
              <CardTitle className={textPrimary}>Crear Nuevo Test A/B</CardTitle>
              <CardDescription className={textSecondary}>
                Configura las dos variantes de mensaje que quieres probar
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className={`block text-sm font-medium mb-2 ${textSecondary}`}>Tipo de Mensaje</label>
                <select
                  value={newTest.message_type}
                  onChange={(e) => setNewTest({ ...newTest, message_type: e.target.value })}
                  className={`w-full px-3 py-2 rounded-lg border ${inputBg}`}
                >
                  <option value="day0_initial">Día 0 - Mensaje Inicial</option>
                  <option value="day0_reminder">Día 0 - Recordatorio (24h)</option>
                  <option value="day3_warm">Día 3 - Seguimiento</option>
                  <option value="day7_final">Día 7 - Mensaje Final</option>
                </select>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className={`block text-sm font-medium mb-2 ${textSecondary}`}>
                    <span className="px-2 py-0.5 bg-blue-500/20 text-blue-400 rounded mr-2">A</span>
                    Variante A
                  </label>
                  <textarea
                    value={newTest.variant_a}
                    onChange={(e) => setNewTest({ ...newTest, variant_a: e.target.value })}
                    placeholder="Escribe el mensaje de la variante A..."
                    rows={6}
                    className={`w-full px-3 py-2 rounded-lg border ${inputBg}`}
                  />
                </div>
                <div>
                  <label className={`block text-sm font-medium mb-2 ${textSecondary}`}>
                    <span className="px-2 py-0.5 bg-orange-500/20 text-orange-400 rounded mr-2">B</span>
                    Variante B
                  </label>
                  <textarea
                    value={newTest.variant_b}
                    onChange={(e) => setNewTest({ ...newTest, variant_b: e.target.value })}
                    placeholder="Escribe el mensaje de la variante B..."
                    rows={6}
                    className={`w-full px-3 py-2 rounded-lg border ${inputBg}`}
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setShowCreate(false)}>
                  Cancelar
                </Button>
                <Button onClick={createTest} disabled={creating} className="bg-purple-600 hover:bg-purple-700">
                  {creating ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Plus className="w-4 h-4 mr-2" />}
                  Crear Test
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {/* Results Summary */}
        <Card className={cardBg}>
          <CardHeader>
            <CardTitle className={`text-lg flex items-center gap-2 ${textPrimary}`}>
              <BarChart3 className="w-5 h-5 text-green-500" />
              Resultados de Tests
            </CardTitle>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="w-6 h-6 animate-spin text-purple-500" />
              </div>
            ) : results.length > 0 ? (
              <div className="space-y-4">
                {results.map((result, idx) => (
                  <div key={idx} className={`p-4 rounded-lg ${theme === 'dark' ? 'bg-slate-700/50' : 'bg-gray-50'}`}>
                    <div className="flex items-center justify-between mb-3">
                      <h4 className={`font-medium ${textPrimary}`}>
                        {messageTypeLabels[result.message_type] || result.message_type}
                      </h4>
                      <span className={`px-3 py-1 rounded-full text-sm font-medium ${
                        result.winner === 'A' ? 'bg-blue-500/20 text-blue-400' :
                        result.winner === 'B' ? 'bg-orange-500/20 text-orange-400' :
                        'bg-gray-500/20 text-gray-400'
                      }`}>
                        <Trophy className="w-4 h-4 inline mr-1" />
                        {result.winner === 'Tie' ? 'Empate' : `Ganador: ${result.winner}`}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="text-center p-3 rounded-lg bg-blue-500/10 border border-blue-500/20">
                        <p className="text-2xl font-bold text-blue-400">{result.variant_a.conversion_rate}%</p>
                        <p className={`text-sm ${textMuted}`}>Variante A</p>
                        <p className={`text-xs ${textMuted}`}>{result.variant_a.converted}/{result.variant_a.sent} convertidos</p>
                      </div>
                      <div className="text-center p-3 rounded-lg bg-orange-500/10 border border-orange-500/20">
                        <p className="text-2xl font-bold text-orange-400">{result.variant_b.conversion_rate}%</p>
                        <p className={`text-sm ${textMuted}`}>Variante B</p>
                        <p className={`text-xs ${textMuted}`}>{result.variant_b.converted}/{result.variant_b.sent} convertidos</p>
                      </div>
                    </div>
                    {result.improvement > 0 && (
                      <p className={`text-sm mt-2 text-center ${textMuted}`}>
                        Diferencia: +{result.improvement}% de mejora
                      </p>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className={`${textMuted} text-center py-8`}>
                No hay resultados aún. Los resultados aparecerán cuando se envíen mensajes.
              </p>
            )}
          </CardContent>
        </Card>

        {/* Active Tests */}
        <Card className={cardBg}>
          <CardHeader>
            <CardTitle className={`text-lg flex items-center gap-2 ${textPrimary}`}>
              <MessageSquare className="w-5 h-5 text-purple-500" />
              Tests Configurados ({tests.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="w-6 h-6 animate-spin text-purple-500" />
              </div>
            ) : tests.length > 0 ? (
              <div className="space-y-4">
                {tests.map((test) => (
                  <div key={test.id} className={`p-4 rounded-lg border ${theme === 'dark' ? 'border-slate-600 bg-slate-700/30' : 'border-gray-200 bg-gray-50'}`}>
                    <div className="flex items-center justify-between mb-3">
                      <div className="flex items-center gap-3">
                        <span className={`px-2 py-1 rounded text-xs font-medium ${
                          test.is_active ? 'bg-green-500/20 text-green-400' : 'bg-gray-500/20 text-gray-400'
                        }`}>
                          {test.is_active ? 'Activo' : 'Inactivo'}
                        </span>
                        <h4 className={`font-medium ${textPrimary}`}>
                          {messageTypeLabels[test.message_type] || test.message_type}
                        </h4>
                      </div>
                      <div className="flex items-center gap-2">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => toggleTest(test.id)}
                          className={test.is_active ? 'text-green-500 hover:text-green-600' : 'text-gray-400 hover:text-gray-500'}
                        >
                          {test.is_active ? <ToggleRight className="w-5 h-5" /> : <ToggleLeft className="w-5 h-5" />}
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => deleteTest(test.id)}
                          className="text-red-500 hover:text-red-600"
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                      <div className={`p-3 rounded-lg ${theme === 'dark' ? 'bg-slate-800' : 'bg-white'} border-l-4 border-blue-500`}>
                        <p className="text-blue-400 font-medium mb-1">Variante A</p>
                        <p className={`${textSecondary} whitespace-pre-wrap text-xs`}>{test.variants?.A?.slice(0, 200)}...</p>
                      </div>
                      <div className={`p-3 rounded-lg ${theme === 'dark' ? 'bg-slate-800' : 'bg-white'} border-l-4 border-orange-500`}>
                        <p className="text-orange-400 font-medium mb-1">Variante B</p>
                        <p className={`${textSecondary} whitespace-pre-wrap text-xs`}>{test.variants?.B?.slice(0, 200)}...</p>
                      </div>
                    </div>
                    <p className={`text-xs mt-2 ${textMuted}`}>
                      Creado: {new Date(test.created_at).toLocaleDateString('es-MX')}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className={`${textMuted} text-center py-8`}>
                No hay tests configurados. Crea uno para comenzar a optimizar tus mensajes.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
}
