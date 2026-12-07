import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { Navbar } from './components/Navbar';
import { ProtectedRoute } from './components/ProtectedRoute';

import { LandingPage } from './pages/LandingPage';
import { SignupClinicPage } from './pages/SignupClinicPage';
import { LoginPage } from './pages/LoginPage';
import { DoctorDashboard } from './pages/DoctorDashboard';
import { ReceptionistDashboard } from './pages/ReceptionistDashboard';
import { TodayQrPage } from './pages/TodayQrPage';
import { PatientBookingPage } from './pages/PatientBookingPage';
import { PatientStatusPage } from './pages/PatientStatusPage';
import { WaitingRoomDisplayPage } from './pages/WaitingRoomDisplayPage';
import { PrivacyPolicyPage } from './pages/PrivacyPolicyPage';
import { TermsPage } from './pages/TermsPage';
import { NotFoundPage } from './pages/NotFoundPage';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AuthProvider>
        <div className="min-h-screen bg-slate-50 flex flex-col text-slate-800">
          <Navbar />
          <main className="flex-1">
            <Routes>
              {/* Public Marketing & Auth */}
              <Route path="/" element={<LandingPage />} />
              <Route path="/signup" element={<SignupClinicPage />} />
              <Route path="/login" element={<LoginPage />} />

              {/* Public Patient Routes (Mobile First) */}
              <Route path="/c/:slug" element={<PatientBookingPage />} />
              <Route path="/status/:accessToken" element={<PatientStatusPage />} />
              <Route path="/privacy" element={<PrivacyPolicyPage />} />
              <Route path="/terms" element={<TermsPage />} />

              {/* Waiting Room TV Display */}
              <Route path="/queue/:slug" element={<WaitingRoomDisplayPage />} />
              <Route path="/live/:slug" element={<WaitingRoomDisplayPage />} />

              {/* Owner / Doctor Portal */}
              <Route
                path="/doctor/dashboard"
                element={
                  <ProtectedRoute allowedRoles={['owner']}>
                    <DoctorDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/doctor/qr"
                element={
                  <ProtectedRoute allowedRoles={['owner']}>
                    <TodayQrPage />
                  </ProtectedRoute>
                }
              />

              {/* Receptionist Portal */}
              <Route
                path="/reception/dashboard"
                element={
                  <ProtectedRoute allowedRoles={['receptionist', 'owner']}>
                    <ReceptionistDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/reception/qr"
                element={
                  <ProtectedRoute allowedRoles={['receptionist', 'owner']}>
                    <TodayQrPage />
                  </ProtectedRoute>
                }
              />

              {/* 404 Fallback */}
              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </main>
        </div>
      </AuthProvider>
    </BrowserRouter>
  );
};

export default App;
