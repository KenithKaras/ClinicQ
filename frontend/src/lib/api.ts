const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export async function apiRequest<T = any>(
  endpoint: string,
  options: RequestInit = {},
  token?: string
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const url = endpoint.startsWith('http') ? endpoint : `${API_BASE}${endpoint}`;
  const response = await fetch(url, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.detail || data.message || `Request failed with status ${response.status}`);
  }

  return data as T;
}

export const api = {
  registerClinic: (payload: {
    clinic_name: string;
    slug: string;
    doctor_name: string;
    email: string;
    password: string;
    phone?: string;
    address?: string;
    timezone?: string;
  }) => apiRequest('/auth/register-clinic', { method: 'POST', body: JSON.stringify(payload) }),

  createStaff: (
    payload: {
      full_name: string;
      email: string;
      password: string;
      phone?: string;
      role: 'receptionist';
    },
    token: string
  ) => apiRequest('/auth/staff', { method: 'POST', body: JSON.stringify(payload) }, token),

  getMyInfo: (token: string) => apiRequest('/auth/me', { method: 'GET' }, token),

  getClinicBySlug: (slug: string) => apiRequest(`/clinics/by-slug/${slug}`, { method: 'GET' }),

  getStaffList: (token: string) => apiRequest('/clinics/staff', { method: 'GET' }, token),

  updateStaffStatus: (staffId: string, isActive: boolean, token: string) =>
    apiRequest(`/clinics/staff/${staffId}/status`, { method: 'PATCH', body: JSON.stringify({ is_active: isActive }) }, token),

  setStaffPassword: (staffId: string, newPassword: string, ownerPassword: string, token: string) =>
    apiRequest(`/clinics/staff/${staffId}/password`, { method: 'POST', body: JSON.stringify({ new_password: newPassword, owner_password: ownerPassword }) }, token),

  getTodayQr: (token: string) => apiRequest('/clinics/today-qr', { method: 'GET' }, token),

  validateQrToken: (slug: string, qrToken: string) => 
    apiRequest(`/clinics/by-slug/${slug}/validate-qr?t=${encodeURIComponent(qrToken)}`, { method: 'GET' }),

  createBooking: (payload: {
    slug: string;
    qr_token: string;
    name: string;
    phone: string;
    reason?: string;
    whatsapp_opt_in?: boolean;
  }) => apiRequest('/bookings', { method: 'POST', body: JSON.stringify(payload) }),

  getBookingStatus: (accessToken: string) =>
    apiRequest(`/appointments/status/${encodeURIComponent(accessToken)}`, { method: 'GET' }),

  // Phase 3 Queue & Consultation Endpoints
  getTodayQueue: (token: string) => apiRequest('/appointments/today', { method: 'GET' }, token),

  confirmAppointment: (id: string, token: string) => 
    apiRequest(`/appointments/${id}/confirm`, { method: 'POST' }, token),

  rejectAppointment: (id: string, token: string) => 
    apiRequest(`/appointments/${id}/reject`, { method: 'POST' }, token),

  updateAppointmentStatus: (id: string, status: 'No-show' | 'Cancelled', token: string) =>
    apiRequest(`/appointments/${id}/status`, { method: 'POST', body: JSON.stringify({ status }) }, token),

  requeueAppointment: (id: string, token: string) =>
    apiRequest(`/appointments/${id}/requeue`, { method: 'POST' }, token),

  callNextPatient: (token: string) =>
    apiRequest('/appointments/call-next', { method: 'POST' }, token),

  markDone: (id: string, billAmount: number, token: string) =>
    apiRequest(`/appointments/${id}/mark-done`, { method: 'POST', body: JSON.stringify({ bill_amount: billAmount }) }, token),

  updateBillAmount: (id: string, billAmount: number, token: string) =>
    apiRequest(`/appointments/${id}/bill-amount`, { method: 'PATCH', body: JSON.stringify({ bill_amount: billAmount }) }, token),

  createWalkIn: (payload: { name: string; phone?: string; reason?: string; whatsapp_opt_in?: boolean }, token: string) =>
    apiRequest('/appointments/walk-in', { method: 'POST', body: JSON.stringify(payload) }, token),

  getLiveQueue: (slug: string) =>
    apiRequest(`/clinics/by-slug/${slug}/live-queue`, { method: 'GET' }),

  // Phase 5 Billing & UPI Endpoints
  claimPayment: (accessToken: string, method: 'upi' | 'cash') =>
    apiRequest(`/appointments/claim-payment/${encodeURIComponent(accessToken)}`, { method: 'POST', body: JSON.stringify({ method }) }),

  getAwaitingPayment: (token: string) =>
    apiRequest('/appointments/awaiting-payment', { method: 'GET' }, token),

  markPaid: (id: string, method: 'upi' | 'cash', referenceNote: string | undefined, token: string) =>
    apiRequest(`/appointments/${id}/mark-paid`, { method: 'POST', body: JSON.stringify({ method, reference_note: referenceNote }) }, token),

  clearPaymentClaim: (id: string, token: string) =>
    apiRequest(`/appointments/${id}/clear-payment-claim`, { method: 'POST' }, token),

  reversePayment: (id: string, reason: string, token: string) =>
    apiRequest(`/appointments/${id}/reverse-payment`, { method: 'POST', body: JSON.stringify({ reason }) }, token),

  updateUpiSettings: (payload: { upi_id: string; upi_payee_name: string; upi_enabled: boolean; password: string }, token: string) =>
    apiRequest('/clinics/settings/upi', { method: 'PATCH', body: JSON.stringify(payload) }, token),

  getFinancialReports: (token: string) =>
    apiRequest('/clinics/reports/financial', { method: 'GET' }, token),

  // Phase 6 Message Notifications Endpoints
  getNotificationSettings: (token: string) =>
    apiRequest('/clinics/settings/notifications', { method: 'GET' }, token),

  updateNotificationSettings: (payload: { notify_sms_enabled: boolean; notify_whatsapp_enabled: boolean; notify_threshold_ahead: number; daily_notification_cap: number }, token: string) =>
    apiRequest('/clinics/settings/notifications', { method: 'PATCH', body: JSON.stringify(payload) }, token),

  getAppointmentNotifications: (appointmentId: string, token: string) =>
    apiRequest(`/notifications/appointments/${appointmentId}`, { method: 'GET' }, token),

  getFailedNotifications: (token: string) =>
    apiRequest('/notifications/failed', { method: 'GET' }, token),

  resendNotification: (appointmentId: string, channel: 'whatsapp' | 'sms', token: string) =>
    apiRequest(`/notifications/resend/${appointmentId}`, { method: 'POST', body: JSON.stringify({ channel }) }, token),

  sendTestNotification: (phone: string, channel: 'whatsapp' | 'sms', token: string) =>
    apiRequest('/notifications/test', { method: 'POST', body: JSON.stringify({ phone, channel }) }, token),

  optOutPhone: (accessToken: string, channel?: string) =>
    apiRequest('/notifications/opt-out', { method: 'POST', body: JSON.stringify({ access_token: accessToken, channel: channel || 'all' }) }),

  getAuditLogs: (token: string, limit: number = 50) =>
    apiRequest(`/clinics/audit-logs?limit=${limit}`, { method: 'GET' }, token),

  erasePatientData: (patientId: string, token: string) =>
    apiRequest(`/clinics/patients/${patientId}`, { method: 'DELETE' }, token),

  // Pilot Readiness Endpoints
  getClinicProfileSettings: (token: string) =>
    apiRequest('/clinics/settings/profile', { method: 'GET' }, token),

  updateClinicProfileSettings: (
    payload: {
      name: string;
      address?: string;
      phone?: string;
      timezone: string;
      avg_consultation_mins: number;
      receptionist_idle_minutes: number;
    },
    token: string
  ) => apiRequest('/clinics/settings/profile', { method: 'PATCH', body: JSON.stringify(payload) }, token),

  cancelPatientBooking: (accessToken: string) =>
    apiRequest(`/bookings/cancel/${encodeURIComponent(accessToken)}`, { method: 'POST' }),

  updatePatientDetails: (
    appointmentId: string,
    payload: { name: string; phone: string },
    token: string
  ) => apiRequest(`/appointments/${appointmentId}/patient-details`, { method: 'PATCH', body: JSON.stringify(payload) }, token),

  notifySessionStarted: (token: string) =>
    apiRequest('/auth/session-started', { method: 'POST' }, token),

  logoutAllSessions: (token: string) =>
    apiRequest('/auth/logout-all', { method: 'POST' }, token),

  getOnboardingStatus: (token: string) =>
    apiRequest('/clinics/onboarding/status', { method: 'GET' }, token),

  markOnboardingStep: (step: 'qr_poster' | 'tv_display', token: string) =>
    apiRequest('/clinics/onboarding/mark-step', { method: 'POST', body: JSON.stringify({ step }) }, token),

  dismissOnboarding: (token: string) =>
    apiRequest('/clinics/onboarding/dismiss', { method: 'POST' }, token),

  getHealth: () => apiRequest('/health', { method: 'GET' }),
};
