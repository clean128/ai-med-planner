import React, { useEffect } from 'react';
import './App.css';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import axios from 'axios';

// Public Pages
import Landing from './pages/Landing';
import Login from './pages/Login';
import Admin from './pages/Admin';
import Privacy from './pages/Privacy';
import Terms from './pages/Terms';
import DataDeletion from './pages/DataDeletion';
import ForgotPassword from './pages/ForgotPassword';
import ResetPassword from './pages/ResetPassword';
import Onboarding from './pages/Onboarding';

// Admin Dashboard
import AdminDashboard from './pages/admin/AdminDashboard';

// Dashboard Pages
import Dashboard from './pages/dashboard/Dashboard';
import ClinicSetup from './pages/dashboard/ClinicSetup';
import AIConfig from './pages/dashboard/AIConfig';
import Training from './pages/dashboard/Training';
import Leads from './pages/dashboard/Leads';
import Appointments from './pages/dashboard/Appointments';
import Conversations from './pages/dashboard/Conversations';
import Integrations from './pages/dashboard/Integrations';
import Subscription from './pages/dashboard/Subscription';
import Reminders from './pages/dashboard/Reminders';
import FollowUpAnalytics from './pages/dashboard/FollowUpAnalytics';
import Team from './pages/dashboard/Team';
import Reviews from './pages/dashboard/Reviews';
import MetaAds from './pages/dashboard/MetaAds';
import MetaCAPI from './pages/dashboard/MetaCAPI';
import TikTokAds from './pages/dashboard/TikTokAds';
import GoogleAds from './pages/dashboard/GoogleAds';
import AdvancedAnalytics from './pages/dashboard/AdvancedAnalytics';
import MassMessaging from './pages/dashboard/MassMessaging';
import WhatsAppSetup from './pages/dashboard/WhatsAppSetup';
import MessengerSetup from './pages/dashboard/MessengerSetup';
import SocialComments from './pages/dashboard/SocialComments';
import ABTesting from './pages/dashboard/ABTesting';
import HotLeads from './pages/dashboard/HotLeads';
import BulkEmail from './pages/dashboard/BulkEmail';

// Setup axios interceptor for handling expired tokens globally
axios.interceptors.response.use(
  (response) => response,
  (error) => {
    // Only logout on actual 401/403 responses, not network errors
    if (error.response && (error.response.status === 401 || error.response.status === 403)) {
      // Don't logout if it's the login endpoint itself
      const url = error.config?.url || '';
      if (!url.includes('/auth/login') && !url.includes('/auth/register')) {
        console.log('🔒 Session expired, clearing credentials');
        localStorage.removeItem('token');
        localStorage.removeItem('clinicId');
        // Redirect to login if not already there
        if (window.location.pathname !== '/login') {
          window.location.href = '/login';
        }
      }
    }
    return Promise.reject(error);
  }
);

// Auth Guard
const PrivateRoute = ({ children }) => {
  const token = localStorage.getItem('token');
  const clinicId = localStorage.getItem('clinicId');
  
  // Both token and clinicId must exist
  if (!token || !clinicId) {
    console.log('🔒 Missing credentials, redirecting to login');
    return <Navigate to="/login" />;
  }
  
  return children;
};

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Public */}
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/admin" element={<Admin />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/terms" element={<Terms />} />
        <Route path="/data-deletion" element={<DataDeletion />} />
        <Route path="/onboarding" element={<PrivateRoute><Onboarding /></PrivateRoute>} />
        
        {/* Super Admin Dashboard */}
        <Route path="/super-admin" element={<AdminDashboard />} />
        
        {/* Dashboard */}
        <Route path="/dashboard" element={<PrivateRoute><Dashboard /></PrivateRoute>} />
        <Route path="/dashboard/clinic" element={<PrivateRoute><ClinicSetup /></PrivateRoute>} />
        <Route path="/dashboard/ai" element={<PrivateRoute><AIConfig /></PrivateRoute>} />
        <Route path="/dashboard/training" element={<PrivateRoute><Training /></PrivateRoute>} />
        <Route path="/dashboard/leads" element={<PrivateRoute><Leads /></PrivateRoute>} />
        <Route path="/dashboard/appointments" element={<PrivateRoute><Appointments /></PrivateRoute>} />
        <Route path="/dashboard/conversations" element={<PrivateRoute><Conversations /></PrivateRoute>} />
        <Route path="/dashboard/integrations" element={<PrivateRoute><Integrations /></PrivateRoute>} />
        <Route path="/dashboard/subscription" element={<PrivateRoute><Subscription /></PrivateRoute>} />
        <Route path="/dashboard/reminders" element={<PrivateRoute><Reminders /></PrivateRoute>} />
        <Route path="/dashboard/follow-up-analytics" element={<PrivateRoute><FollowUpAnalytics /></PrivateRoute>} />
        <Route path="/dashboard/reviews" element={<PrivateRoute><Reviews /></PrivateRoute>} />
        <Route path="/dashboard/meta-ads" element={<PrivateRoute><MetaAds /></PrivateRoute>} />
        <Route path="/dashboard/meta-capi" element={<PrivateRoute><MetaCAPI /></PrivateRoute>} />
        <Route path="/dashboard/tiktok-ads" element={<PrivateRoute><TikTokAds /></PrivateRoute>} />
        <Route path="/dashboard/google-ads" element={<PrivateRoute><GoogleAds /></PrivateRoute>} />
        <Route path="/dashboard/team" element={<PrivateRoute><Team /></PrivateRoute>} />
        <Route path="/dashboard/analytics" element={<PrivateRoute><AdvancedAnalytics /></PrivateRoute>} />
        <Route path="/dashboard/mass-messaging" element={<PrivateRoute><MassMessaging /></PrivateRoute>} />
        <Route path="/dashboard/whatsapp-setup" element={<PrivateRoute><WhatsAppSetup /></PrivateRoute>} />
        <Route path="/dashboard/messenger-setup" element={<PrivateRoute><MessengerSetup /></PrivateRoute>} />
        <Route path="/dashboard/social-comments" element={<PrivateRoute><SocialComments /></PrivateRoute>} />
        <Route path="/dashboard/ab-testing" element={<PrivateRoute><ABTesting /></PrivateRoute>} />
        <Route path="/dashboard/hot-leads" element={<PrivateRoute><HotLeads /></PrivateRoute>} />
        <Route path="/dashboard/bulk-email" element={<PrivateRoute><BulkEmail /></PrivateRoute>} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
