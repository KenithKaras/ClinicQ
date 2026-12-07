import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../lib/api';
import { supabase } from '../lib/supabase';
import { enableAudio, disableAudio, isAudioEnabled, playChime } from '../lib/sound';
import { 
  Building2, 
  Users, 
  Clock, 
  PhoneCall, 
  QrCode, 
  UserPlus, 
  CheckCircle2, 
  XCircle, 
  AlertCircle, 
  Volume2, 
  VolumeX, 
  Loader2, 
  RefreshCw, 
  Calendar,
  UserCheck,
  ChevronRight,
  RotateCcw,
  Ban,
  Tv,
  IndianRupee,
  Smartphone,
  Banknote,
  Receipt,
  AlertTriangle,
  Printer,
  Edit3
} from 'lucide-react';
import { OfflineBanner } from '../components/OfflineBanner';
import { InactivityModal } from '../components/InactivityModal';
import { PrintableTokenSlip } from '../components/PrintableTokenSlip';
import { EditPatientModal } from '../components/EditPatientModal';

export const ReceptionistDashboard: React.FC = () => {
  const { token, clinic, profile } = useAuth();

  const [queueData, setQueueData] = useState<any>(null);
  const [awaitingPayments, setAwaitingPayments] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Active view tab: 'queue' or 'awaiting'
  const [activeTab, setActiveTab] = useState<'queue' | 'awaiting'>('queue');

  // Audio State
  const [audioActive, setAudioActive] = useState(isAudioEnabled());

  // Action Loading states
  const [callingNext, setCallingNext] = useState(false);
  const [actionLoadingId, setActionLoadingId] = useState<string | null>(null);

  // Walk-in modal state
  const [showWalkInModal, setShowWalkInModal] = useState(false);
  const [walkInName, setWalkInName] = useState('');
  const [walkInPhone, setWalkInPhone] = useState('');
  const [walkInReason, setWalkInReason] = useState('');
  const [walkInWhatsappOptIn, setWalkInWhatsappOptIn] = useState(false);
  const [walkInSubmitting, setWalkInSubmitting] = useState(false);
  const [walkInResult, setWalkInResult] = useState<any>(null);

  // Phase 5 Mark Paid Modal state
  const [paidModalItem, setPaidModalItem] = useState<any | null>(null);
  const [paymentMethod, setPaymentMethod] = useState<'cash' | 'upi'>('cash');
  const [referenceNote, setReferenceNote] = useState('');
  const [markingPaid, setMarkingPaid] = useState(false);

  // Pilot Readiness: Offline Tracking, Token Slip & Patient Correction
  const [lastUpdated, setLastUpdated] = useState<Date | null>(new Date());
  const [selectedSlip, setSelectedSlip] = useState<{
    clinicName: string;
    tokenNumber: number;
    appointmentDate: string;
    clinicTimezone?: string;
  } | null>(null);
  const [selectedEditPatient, setSelectedEditPatient] = useState<{
    appointmentId: string;
    name: string;
    phone: string;
  } | null>(null);

  const prevPendingCountRef = useRef<number>(0);

  const fetchDashboardData = async (isSilent = false) => {
    if (!token) return;
    try {
      if (!isSilent) setLoading(true);
      const [queueRes, awaitingRes] = await Promise.all([
        api.getTodayQueue(token),
        api.getAwaitingPayment(token).catch(() => []),
      ]);
      
      if (prevPendingCountRef.current < queueRes.pending.length) {
        playChime();
      }
      prevPendingCountRef.current = queueRes.pending.length;

      setQueueData(queueRes);
      setAwaitingPayments(awaitingRes || []);
      setLastUpdated(new Date());
      setError(null);
    } catch (err: any) {
      console.error('Failed to load dashboard:', err);
      setError(err.message || 'Failed to fetch queue data.');
    } finally {
      if (!isSilent) setLoading(false);
    }
  };

  useEffect(() => {
    fetchDashboardData();

    // Auto-refresh when tab is unhidden / device wakes from sleep or network reconnects
    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        fetchDashboardData(true);
      }
    };
    const handleOnline = () => {
      fetchDashboardData(true);
    };

    document.addEventListener('visibilitychange', handleVisibility);
    window.addEventListener('online', handleOnline);

    return () => {
      document.removeEventListener('visibilitychange', handleVisibility);
      window.removeEventListener('online', handleOnline);
    };
  }, [token]);

  // Supabase Realtime Subscription (Staff JWT authenticated & filtered by clinic_id)
  useEffect(() => {
    if (!clinic?.id || !token) return;

    supabase.realtime.setAuth(token);

    // After lockdown, staff dashboards listen exclusively to queue_status version bumps.
    // The database trigger fn_bump_queue_status_version bumps version on every appointment
    // insert, delete, status transition, payment claim, and payment completion.
    const channel = supabase
      .channel(`clinic-reception-${clinic.id}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'queue_status',
          filter: `clinic_id=eq.${clinic.id}`,
        },
        () => {
          fetchDashboardData(true);
        }
      )
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
    };
  }, [clinic?.id, token]);

  const toggleSound = () => {
    if (audioActive) {
      disableAudio();
      setAudioActive(false);
    } else {
      const ok = enableAudio();
      if (ok) setAudioActive(true);
    }
  };

  // Queue actions
  const handleConfirm = async (appointmentId: string) => {
    if (!token) return;
    setActionLoadingId(appointmentId);
    setActionNotice(null);
    try {
      const res = await api.confirmAppointment(appointmentId, token);
      setActionNotice({ type: 'success', message: `Confirmed! Assigned Token #${res.token_number}.` });
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to confirm.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  const handleReject = async (appointmentId: string) => {
    if (!token) return;
    setActionLoadingId(appointmentId);
    setActionNotice(null);
    try {
      await api.rejectAppointment(appointmentId, token);
      setActionNotice({ type: 'success', message: 'Appointment rejected.' });
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to reject.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  const handleCallNext = async () => {
    if (!token) return;
    setCallingNext(true);
    setActionNotice(null);
    try {
      const res = await api.callNextPatient(token);
      setActionNotice({ type: 'success', message: res.message });
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Could not call next patient.' });
    } finally {
      setCallingNext(false);
    }
  };

  // Phase 5: Mark Paid Action
  const handleOpenMarkPaid = (item: any) => {
    setPaidModalItem(item);
    setPaymentMethod(item.payment_claimed_method === 'upi' ? 'upi' : 'cash');
    setReferenceNote('');
  };

  const handleConfirmMarkPaid = async () => {
    if (!token || !paidModalItem) return;
    setMarkingPaid(true);
    try {
      const res = await api.markPaid(paidModalItem.id, paymentMethod, referenceNote || undefined, token);
      setActionNotice({ type: 'success', message: res.message });
      setPaidModalItem(null);
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to mark as Paid.' });
    } finally {
      setMarkingPaid(false);
    }
  };

  // Phase 5: One-tap close for zero bills (₹0)
  const handleCloseFreeBill = async (appointmentId: string) => {
    if (!token) return;
    setActionLoadingId(appointmentId);
    try {
      await api.markPaid(appointmentId, 'cash', 'Free consultation', token);
      setActionNotice({ type: 'success', message: 'Free consultation bill completed.' });
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to close bill.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  // Phase 5: Clear Payment Claim ("Payment not received")
  const handleClearClaim = async (appointmentId: string) => {
    if (!token) return;
    setActionLoadingId(appointmentId);
    try {
      await api.clearPaymentClaim(appointmentId, token);
      setActionNotice({ type: 'success', message: 'Payment claim cleared. Patient will be notified.' });
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to clear claim.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  const handleWalkInSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !walkInName.trim()) return;
    setWalkInSubmitting(true);
    setWalkInResult(null);

    try {
      const res = await api.createWalkIn({
        name: walkInName.trim(),
        phone: walkInPhone.trim() || undefined,
        reason: walkInReason.trim() || undefined,
        whatsapp_opt_in: walkInWhatsappOptIn,
      }, token);

      setWalkInResult(res);
      setWalkInName('');
      setWalkInPhone('');
      setWalkInReason('');
      setWalkInWhatsappOptIn(false);
      await fetchDashboardData(true);
    } catch (err: any) {
      setWalkInResult({ error: err.message || 'Failed to register walk-in.' });
    } finally {
      setWalkInSubmitting(false);
    }
  };

  // Phase 6: Manual resend notification
  const handleResendAlert = async (appointmentId: string, channel: 'whatsapp' | 'sms' = 'whatsapp') => {
    if (!token) return;
    setActionLoadingId(appointmentId);
    try {
      const res = await api.resendNotification(appointmentId, channel, token);
      setActionNotice({ type: 'success', message: `${res.message} (${res.resends_remaining} remaining)` });
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to resend alert.' });
    } finally {
      setActionLoadingId(null);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <OfflineBanner lastUpdated={lastUpdated} onReconnect={() => fetchDashboardData(true)} />
      <InactivityModal />
      
      {/* Top Header Banner */}
      <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-teal-600 uppercase tracking-wider mb-1">
            <Building2 className="w-4 h-4" />
            <span>{clinic?.name || 'Clinic'} &bull; Reception Desk</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
            Patient Flow & Reception Desk
          </h1>
          <p className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
            <Calendar className="w-3.5 h-3.5 text-slate-400" />
            <span>{queueData?.date || new Date().toISOString().split('T')[0]}</span>
            <span>&bull;</span>
            <span>Timezone: {clinic?.timezone}</span>
          </p>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-3 flex-wrap">
          <button
            onClick={toggleSound}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl border text-xs font-semibold transition ${
              audioActive 
                ? 'bg-teal-50 border-teal-200 text-teal-700 hover:bg-teal-100' 
                : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100'
            }`}
            title={audioActive ? 'Audio chime enabled for new bookings' : 'Click to enable audio notifications'}
          >
            {audioActive ? <Volume2 className="w-4 h-4 text-teal-600" /> : <VolumeX className="w-4 h-4 text-slate-400" />}
            <span>{audioActive ? 'Sound On' : 'Enable Sound'}</span>
          </button>

          <Link
            to="/reception/qr"
            className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm transition"
          >
            <QrCode className="w-4 h-4 text-teal-600" />
            <span>QR Poster</span>
          </Link>

          {clinic?.slug && (
            <a
              href={`/queue/${clinic.slug}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm transition"
              title="Open Live Waiting Room TV Display"
            >
              <Tv className="w-4 h-4 text-teal-600" />
              <span>TV Display</span>
            </a>
          )}

          <button
            onClick={() => { setShowWalkInModal(true); setWalkInResult(null); }}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold shadow-sm transition"
          >
            <UserPlus className="w-4 h-4" />
            <span>Add Walk-in</span>
          </button>

          <button
            onClick={handleCallNext}
            disabled={callingNext || loading}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-md shadow-teal-600/25 transition disabled:opacity-50"
          >
            {callingNext ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <PhoneCall className="w-4 h-4" />
            )}
            <span>Call Next</span>
          </button>
        </div>
      </div>

      {/* Read-Only Mode Banner */}
      {clinic?.read_only && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-amber-600 shrink-0" />
          <div>
            <span className="font-bold block">Clinic Subscription Expired (Read-Only Mode)</span>
            <span>Your clinic subscription or trial has expired. Queue actions are currently restricted to viewing. Please notify the doctor.</span>
          </div>
        </div>
      )}

      {/* Action Notice Toast */}
      {actionNotice && (
        <div className={`p-4 rounded-2xl border text-xs flex items-center justify-between gap-3 animate-fade-in ${
          actionNotice.type === 'success' 
            ? 'bg-emerald-50 border-emerald-200 text-emerald-800' 
            : 'bg-red-50 border-red-200 text-red-700'
        }`}>
          <div className="flex items-center gap-2">
            {actionNotice.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />
            )}
            <span>{actionNotice.message}</span>
          </div>
          <button 
            onClick={() => setActionNotice(null)}
            className="text-slate-400 hover:text-slate-600 text-xs font-bold px-1"
          >
            &times;
          </button>
        </div>
      )}

      {/* Phase 6: Failed Notification Deliveries Alert Banner */}
      {queueData && [...(queueData.waiting || []), ...(queueData.pending || [])].some((a: any) => a.has_failed_notification) && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-800 text-xs flex items-center justify-between gap-3 shadow-sm">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
            <span>One or more SMS/WhatsApp delivery attempts failed. Check delivery badges below to resend.</span>
          </div>
        </div>
      )}

      {/* 5 Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {/* Now Serving */}
        <div className="bg-gradient-to-br from-teal-800 to-teal-900 rounded-2xl p-4 text-white shadow-sm flex items-center justify-between">
          <div>
            <span className="text-[10px] font-bold text-teal-300 uppercase tracking-wider">Now Serving</span>
            <div className="text-2xl font-black mt-0.5">
              {queueData?.current_token ? `#${queueData.current_token}` : '—'}
            </div>
            <span className="text-[10px] text-teal-200 truncate block max-w-[120px]">
              {queueData?.in_consultation ? queueData.in_consultation.patient_name : 'None active'}
            </span>
          </div>
          <div className="w-10 h-10 rounded-xl bg-teal-700/60 flex items-center justify-center text-teal-200">
            <UserCheck className="w-5 h-5" />
          </div>
        </div>

        {/* Pending Bookings */}
        <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-sm flex items-center justify-between">
          <div>
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Pending</span>
            <div className="text-2xl font-black text-amber-600 mt-0.5">
              {queueData?.stats?.pending_count ?? 0}
            </div>
            <span className="text-[10px] text-slate-400">Needs confirm</span>
          </div>
          <div className="w-10 h-10 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center">
            <Clock className="w-5 h-5" />
          </div>
        </div>

        {/* In Waiting Lounge */}
        <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-sm flex items-center justify-between">
          <div>
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Waiting</span>
            <div className="text-2xl font-black text-blue-600 mt-0.5">
              {queueData?.stats?.waiting_count ?? 0}
            </div>
            <span className="text-[10px] text-slate-400">Tokens issued</span>
          </div>
          <div className="w-10 h-10 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center">
            <Users className="w-5 h-5" />
          </div>
        </div>

        {/* Awaiting Payment (Phase 5) */}
        <button
          onClick={() => setActiveTab('awaiting')}
          className={`p-4 rounded-2xl border text-left shadow-sm flex items-center justify-between transition ${
            activeTab === 'awaiting' 
              ? 'bg-amber-50/70 border-amber-300 ring-2 ring-amber-400/30' 
              : 'bg-white border-slate-200/90 hover:border-amber-200'
          }`}
        >
          <div>
            <span className="text-[10px] font-bold text-amber-700 uppercase tracking-wider">Awaiting Payment</span>
            <div className="text-2xl font-black text-amber-700 mt-0.5">
              {awaitingPayments.length}
            </div>
            <span className="text-[10px] text-amber-600 font-medium">Click to collect</span>
          </div>
          <div className="w-10 h-10 rounded-xl bg-amber-100 text-amber-700 flex items-center justify-center">
            <IndianRupee className="w-5 h-5" />
          </div>
        </button>

        {/* Done Today */}
        <div className="bg-white rounded-2xl border border-slate-200/90 p-4 shadow-sm flex items-center justify-between">
          <div>
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Done Today</span>
            <div className="text-2xl font-black text-emerald-600 mt-0.5">
              {queueData?.stats?.done_count ?? 0}
            </div>
            <span className="text-[10px] text-emerald-600 font-medium">Completed</span>
          </div>
          <div className="w-10 h-10 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Navigation Tab Bar */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-2">
        <button
          onClick={() => setActiveTab('queue')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 ${
            activeTab === 'queue'
              ? 'bg-teal-600 text-white shadow-sm'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <Users className="w-4 h-4" />
          <span>Patient Queue (Pending & Waiting)</span>
        </button>

        <button
          onClick={() => setActiveTab('awaiting')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 relative ${
            activeTab === 'awaiting'
              ? 'bg-amber-600 text-white shadow-sm'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <Receipt className="w-4 h-4" />
          <span>Awaiting Billing & Payment</span>
          {awaitingPayments.length > 0 && (
            <span className="px-1.5 py-0.2 rounded-full bg-white text-amber-800 text-[10px] font-black">
              {awaitingPayments.length}
            </span>
          )}
        </button>
      </div>

      {/* VIEW 1: PATIENT QUEUE (Pending on Left, Active on Right) */}
      {activeTab === 'queue' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Pending Bookings List (5 cols) */}
          <div className="lg:col-span-5 bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                  <Clock className="w-4 h-4 text-amber-600" />
                  Pending QR Bookings
                </h2>
                <p className="text-[11px] text-slate-400">Requires receptionist verification</p>
              </div>
              <span className="px-2.5 py-1 rounded-full bg-amber-100 text-amber-800 text-xs font-bold">
                {queueData?.pending?.length || 0}
              </span>
            </div>

            {loading ? (
              <div className="py-12 text-center text-slate-400 text-xs flex flex-col items-center justify-center gap-2">
                <Loader2 className="w-5 h-5 animate-spin text-teal-600" />
                <span>Loading pending bookings...</span>
              </div>
            ) : queueData?.pending?.length === 0 ? (
              <div className="py-12 text-center text-slate-400 text-xs">
                <CheckCircle2 className="w-8 h-8 text-slate-200 mx-auto mb-2" />
                <p className="font-semibold text-slate-600">No pending bookings right now</p>
                <p className="text-[11px] mt-0.5">New QR scans will appear here instantly.</p>
              </div>
            ) : (
              <div className="space-y-3 max-h-[600px] overflow-y-auto pr-1">
                {queueData.pending.map((item: any) => (
                  <div 
                    key={item.id} 
                    className="p-4 rounded-2xl border border-slate-200 bg-slate-50/60 hover:bg-slate-50 transition space-y-3"
                  >
                    <div className="flex items-start justify-between">
                      <div>
                        <h3 className="text-sm font-bold text-slate-900">{item.patient_name}</h3>
                        <p className="text-xs text-slate-500 font-mono mt-0.5">{item.masked_phone}</p>
                      </div>
                      <span className="text-[10px] text-slate-400 font-medium">
                        {new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>

                    {item.reason && (
                      <p className="text-xs text-slate-600 bg-white p-2.5 rounded-xl border border-slate-100">
                        <span className="font-semibold text-slate-700">Reason:</span> {item.reason}
                      </p>
                    )}

                    <div className="flex items-center gap-2 pt-1">
                      <button
                        onClick={() => handleConfirm(item.id)}
                        disabled={actionLoadingId === item.id}
                        className="flex-1 py-2 px-3 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition flex items-center justify-center gap-1.5 disabled:opacity-50"
                      >
                        {actionLoadingId === item.id ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <CheckCircle2 className="w-3.5 h-3.5" />
                        )}
                        <span>Confirm & Issue Token</span>
                      </button>

                      <button
                        onClick={() => handleReject(item.id)}
                        disabled={actionLoadingId === item.id}
                        className="py-2 px-3 rounded-xl bg-white hover:bg-red-50 text-red-600 border border-slate-200 text-xs font-semibold transition disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Active Queue Section (7 cols) */}
          <div className="lg:col-span-7 bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                  <Users className="w-4 h-4 text-teal-600" />
                  Active Queue Today
                </h2>
                <p className="text-[11px] text-slate-400">Ordered by consultation sequence</p>
              </div>
              <span className="text-xs font-semibold text-slate-500">
                Total Issued: <strong>{queueData?.total_tokens_issued || 0}</strong>
              </span>
            </div>

            {queueData?.in_consultation && (
              <div className="p-4 rounded-2xl bg-teal-50 border border-teal-200 flex items-center justify-between gap-4">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-xl bg-teal-600 text-white flex flex-col items-center justify-center shadow-sm">
                    <span className="text-[10px] font-bold uppercase">Token</span>
                    <span className="text-lg font-black leading-none">#{queueData.in_consultation.token_number}</span>
                  </div>
                  <div>
                    <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 text-[10px] font-bold uppercase">
                      In Consultation
                    </span>
                    <h3 className="text-sm font-bold text-slate-900 mt-1">{queueData.in_consultation.patient_name}</h3>
                    <p className="text-xs text-slate-500 font-mono">{queueData.in_consultation.masked_phone}</p>
                  </div>
                </div>
                <span className="text-xs font-bold text-teal-700 bg-white/80 px-3 py-1.5 rounded-xl border border-teal-100">
                  With Doctor
                </span>
              </div>
            )}

            {loading ? (
              <div className="py-12 text-center text-slate-400 text-xs flex flex-col items-center justify-center gap-2">
                <Loader2 className="w-5 h-5 animate-spin text-teal-600" />
                <span>Loading queue list...</span>
              </div>
            ) : queueData?.waiting?.length === 0 && !queueData?.in_consultation ? (
              <div className="py-12 text-center text-slate-400 text-xs">
                <Users className="w-8 h-8 text-slate-200 mx-auto mb-2" />
                <p className="font-semibold text-slate-600">Queue is currently empty</p>
                <p className="text-[11px] mt-0.5">Confirm pending bookings or add walk-in patients.</p>
              </div>
            ) : (
              <div className="space-y-3 max-h-[600px] overflow-y-auto pr-1">
                {queueData?.waiting?.map((item: any, idx: number) => (
                  <div 
                    key={item.id} 
                    className="p-4 rounded-2xl border border-slate-200/80 bg-white hover:border-slate-300 transition flex items-center justify-between gap-4"
                  >
                    <div className="flex items-center gap-3.5">
                      <div className="w-11 h-11 rounded-xl bg-slate-100 text-slate-700 flex flex-col items-center justify-center font-mono shrink-0">
                        <span className="text-[9px] font-bold text-slate-400 uppercase">Token</span>
                        <span className="text-base font-black">#{item.token_number}</span>
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <h3 className="text-sm font-bold text-slate-900">{item.patient_name}</h3>
                          {idx === 0 && (
                            <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 text-[10px] font-bold">
                              Next in Line
                            </span>
                          )}
                          {item.requeue_order && (
                            <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[10px] font-bold">
                              Re-queued
                            </span>
                          )}
                          {item.has_failed_notification && (
                            <span className="px-2 py-0.5 rounded-full bg-red-100 text-red-700 text-[10px] font-bold">
                              ⚠️ Alert Failed
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2 text-xs text-slate-400 font-mono mt-0.5">
                          <span>{item.masked_phone}</span>
                          {item.whatsapp_opt_in && (
                            <span className="text-[10px] text-teal-600 bg-teal-50 px-1.5 py-0.2 rounded font-sans font-semibold">
                              WhatsApp
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => setSelectedSlip({
                          clinicName: clinic?.name || 'Clinic',
                          tokenNumber: item.token_number,
                          appointmentDate: queueData?.date || new Date().toISOString().split('T')[0],
                          clinicTimezone: clinic?.timezone || 'Asia/Kolkata',
                        })}
                        className="py-1 px-2.5 rounded-lg border border-teal-200 bg-teal-50 hover:bg-teal-100 text-[11px] font-semibold text-teal-800 transition flex items-center gap-1"
                        title="Print 80mm receipt slip"
                      >
                        <Printer className="w-3.5 h-3.5 text-teal-600" />
                        <span>Print slip</span>
                      </button>

                      <button
                        onClick={() => setSelectedEditPatient({
                          appointmentId: item.id,
                          name: item.patient_name,
                          phone: item.patient_phone || '',
                        })}
                        className="py-1 px-2 rounded-lg border border-slate-200 hover:bg-slate-50 text-[11px] font-semibold text-slate-600 transition flex items-center gap-1"
                        title="Edit patient details"
                      >
                        <Edit3 className="w-3.5 h-3.5 text-slate-500" />
                        <span>Edit</span>
                      </button>

                      <button
                        onClick={() => handleResendAlert(item.id, item.whatsapp_opt_in ? 'whatsapp' : 'sms')}
                        disabled={item.manual_resends_count >= 3 || actionLoadingId === item.id}
                        className="py-1 px-2.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-[11px] font-semibold text-slate-600 transition disabled:opacity-40"
                        title={item.manual_resends_count >= 3 ? "Maximum 3 resends reached" : "Resend status SMS/WhatsApp"}
                      >
                        Resend ({3 - (item.manual_resends_count || 0)} left)
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* VIEW 2: AWAITING BILLING & PAYMENT (PHASE 5) */}
      {activeTab === 'awaiting' && (
        <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                <Receipt className="w-5 h-5 text-amber-600" />
                Awaiting Payment Settlement
              </h2>
              <p className="text-[11px] text-slate-400">
                Lists all unpaid completed consultations. Check cash drawer or UPI app before marking Paid.
              </p>
            </div>
            <button
              onClick={() => fetchDashboardData(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-600 hover:bg-slate-50 transition"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh Bills</span>
            </button>
          </div>

          {awaitingPayments.length === 0 ? (
            <div className="py-16 text-center text-slate-400 text-xs">
              <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto mb-3" />
              <p className="font-bold text-slate-700 text-sm">All Bills Are Settled</p>
              <p className="text-[11px] text-slate-400 mt-1">There are no unpaid consultations waiting for billing.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {awaitingPayments.map((item: any) => (
                <div
                  key={item.id}
                  className={`p-4 rounded-2xl border transition flex flex-col sm:flex-row sm:items-center justify-between gap-4 ${
                    item.is_older_day 
                      ? 'bg-amber-50/40 border-amber-300' 
                      : item.payment_claimed_method 
                      ? 'bg-teal-50/30 border-teal-200' 
                      : 'bg-white border-slate-200/80 hover:border-slate-300'
                  }`}
                >
                  {/* Left: Patient & Token info */}
                  <div className="flex items-start gap-3.5">
                    <div className="w-12 h-12 rounded-xl bg-slate-100 text-slate-800 flex flex-col items-center justify-center font-mono shrink-0">
                      <span className="text-[9px] font-bold text-slate-400 uppercase">Token</span>
                      <span className="text-base font-black">#{item.token_number || '—'}</span>
                    </div>

                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <h3 className="text-sm font-bold text-slate-900">{item.patient_name}</h3>
                        
                        {/* Older day unpaid badge */}
                        {item.is_older_day && (
                          <span className="px-2.5 py-0.5 rounded-full bg-red-100 text-red-800 text-[10px] font-extrabold flex items-center gap-1">
                            <AlertTriangle className="w-3 h-3 text-red-600" />
                            <span>{item.unpaid_since_text}</span>
                          </span>
                        )}

                        {/* Patient claimed payment badges */}
                        {item.payment_claimed_method === 'upi' && (
                          <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 text-[10px] font-bold flex items-center gap-1">
                            <Smartphone className="w-3 h-3 text-teal-600" />
                            <span>Flagged: Paid via UPI</span>
                          </span>
                        )}
                        {item.payment_claimed_method === 'cash' && (
                          <span className="px-2 py-0.5 rounded-full bg-blue-100 text-blue-800 text-[10px] font-bold flex items-center gap-1">
                            <Banknote className="w-3 h-3 text-blue-600" />
                            <span>Flagged: Paying Cash</span>
                          </span>
                        )}
                      </div>

                      <p className="text-xs text-slate-500 font-mono flex items-center gap-2">
                        <span>{item.masked_phone || 'Walk-in'}</span>
                        <span>&bull;</span>
                        <span>Date: {item.appointment_date}</span>
                      </p>
                    </div>
                  </div>

                  {/* Right: Bill Amount & Staff Actions */}
                  <div className="flex items-center gap-3 self-end sm:self-center">
                    <div className="text-right mr-2">
                      <span className="text-[10px] text-slate-400 uppercase font-semibold block">Bill Amount</span>
                      <span className="text-lg font-black text-slate-900">
                        ₹{item.bill_amount ? item.bill_amount.toFixed(2) : '0.00'}
                      </span>
                    </div>

                    {/* Zero bill one-tap close */}
                    {item.bill_amount === 0 ? (
                      <button
                        onClick={() => handleCloseFreeBill(item.id)}
                        disabled={actionLoadingId === item.id}
                        className="py-2.5 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50"
                      >
                        {actionLoadingId === item.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Close Free Bill (₹0)'}
                      </button>
                    ) : (
                      <>
                        {/* Clear claim button if patient flagged claim */}
                        {item.payment_claimed_method && (
                          <button
                            onClick={() => handleClearClaim(item.id)}
                            disabled={actionLoadingId === item.id}
                            className="py-2.5 px-3 rounded-xl border border-slate-200 bg-white hover:bg-red-50 text-red-600 text-xs font-semibold transition disabled:opacity-50 flex items-center gap-1"
                            title="Patient claimed payment but money was not received"
                          >
                            {actionLoadingId === item.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                            <span>Payment Not Received</span>
                          </button>
                        )}

                        {/* Mark Paid button opens verification modal */}
                        <button
                          onClick={() => handleOpenMarkPaid(item)}
                          className="py-2.5 px-4 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition flex items-center gap-1.5"
                        >
                          <IndianRupee className="w-3.5 h-3.5" />
                          <span>Mark Paid</span>
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* PHASE 5: MARK PAID VERIFICATION MODAL */}
      {paidModalItem && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-5 animate-scale-up">
            <div className="border-b border-slate-100 pb-3">
              <span className="text-[11px] font-bold text-teal-600 uppercase tracking-wider">
                Settle Consultation Fee
              </span>
              <h3 className="text-lg font-black text-slate-900 mt-0.5">
                Confirm Payment Receipt
              </h3>
              <p className="text-xs text-slate-500 mt-1">
                Token #{paidModalItem.token_number} &bull; {paidModalItem.patient_name}
              </p>
            </div>

            {/* Total Amount Confirmation */}
            <div className="p-4 rounded-2xl bg-teal-50/80 border border-teal-200 text-center">
              <span className="text-xs font-bold text-teal-800 uppercase tracking-wider block">Total Received</span>
              <div className="text-3xl font-black text-teal-900 mt-0.5">
                ₹{paidModalItem.bill_amount.toFixed(2)}
              </div>
            </div>

            {/* Method Toggle: Cash vs UPI */}
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-slate-700">Payment Method</label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setPaymentMethod('cash')}
                  className={`py-2.5 px-4 rounded-xl border text-xs font-bold flex items-center justify-center gap-2 transition ${
                    paymentMethod === 'cash'
                      ? 'bg-slate-900 text-white border-slate-900 shadow-sm'
                      : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <Banknote className="w-4 h-4" />
                  <span>Cash</span>
                </button>

                <button
                  type="button"
                  onClick={() => setPaymentMethod('upi')}
                  className={`py-2.5 px-4 rounded-xl border text-xs font-bold flex items-center justify-center gap-2 transition ${
                    paymentMethod === 'upi'
                      ? 'bg-teal-600 text-white border-teal-600 shadow-sm'
                      : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <Smartphone className="w-4 h-4" />
                  <span>UPI Direct</span>
                </button>
              </div>
            </div>

            {/* Reference Note Input */}
            <div className="space-y-1">
              <label className="text-xs font-bold text-slate-700">
                Reference / Note <span className="text-slate-400 font-normal">(Optional)</span>
              </label>
              <input
                type="text"
                placeholder={paymentMethod === 'upi' ? 'e.g. Last 4 digits of UPI ref / UTR' : 'e.g. Paid at front desk'}
                value={referenceNote}
                onChange={(e) => setReferenceNote(e.target.value)}
                maxLength={100}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
              />
            </div>

            {/* Soundbox Verification Reminder Hint */}
            <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-amber-800 text-[11px] flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>Check the amount in your UPI app or soundbox before marking. This action cannot be repeated.</span>
            </div>

            {/* Modal Actions */}
            <div className="flex items-center gap-3 pt-2">
              <button
                type="button"
                onClick={() => setPaidModalItem(null)}
                disabled={markingPaid}
                className="flex-1 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition"
              >
                Cancel
              </button>

              <button
                type="button"
                onClick={handleConfirmMarkPaid}
                disabled={markingPaid}
                className="flex-1 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-md transition flex items-center justify-center gap-1.5 disabled:opacity-50"
              >
                {markingPaid ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                <span>Confirm Paid</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* WALK-IN PATIENT MODAL */}
      {showWalkInModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4 animate-scale-up">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">Add Walk-in Patient</h3>
                <p className="text-xs text-slate-400">Issues immediate queue token straight to Waiting</p>
              </div>
              <button 
                onClick={() => setShowWalkInModal(false)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                &times;
              </button>
            </div>

            {walkInResult && (
              <div className={`p-3.5 rounded-xl text-xs flex items-center justify-between gap-3 ${
                walkInResult.error 
                  ? 'bg-red-50 text-red-700 border border-red-200' 
                  : 'bg-emerald-50 text-emerald-800 border border-emerald-200'
              }`}>
                <span>{walkInResult.error ? walkInResult.error : walkInResult.message}</span>
                {walkInResult.token_number && (
                  <button
                    type="button"
                    onClick={() => setSelectedSlip({
                      clinicName: clinic?.name || 'Clinic',
                      tokenNumber: walkInResult.token_number,
                      appointmentDate: queueData?.date || new Date().toISOString().split('T')[0],
                      clinicTimezone: clinic?.timezone || 'Asia/Kolkata',
                    })}
                    className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-bold text-xs flex items-center gap-1 shrink-0"
                  >
                    <Printer className="w-3.5 h-3.5" />
                    <span>Print Slip</span>
                  </button>
                )}
              </div>
            )}

            <form onSubmit={handleWalkInSubmit} className="space-y-3">
              <div>
                <label className="text-xs font-semibold text-slate-700 block mb-1">Patient Name *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Ramesh Kumar"
                  value={walkInName}
                  onChange={(e) => setWalkInName(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700 block mb-1">
                  Mobile Number <span className="text-slate-400 font-normal">(Optional)</span>
                </label>
                <input
                  type="tel"
                  placeholder="e.g. 9876543210"
                  value={walkInPhone}
                  onChange={(e) => setWalkInPhone(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-700 block mb-1">Reason for Visit</label>
                <input
                  type="text"
                  placeholder="e.g. General checkup, Fever"
                  value={walkInReason}
                  onChange={(e) => setWalkInReason(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              {/* WhatsApp Opt-in toggle */}
              <div className="flex items-center gap-2 p-2.5 bg-slate-50 rounded-xl border border-slate-100">
                <input
                  id="walkin_wa_opt"
                  type="checkbox"
                  checked={walkInWhatsappOptIn}
                  onChange={(e) => setWalkInWhatsappOptIn(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500 cursor-pointer"
                />
                <label htmlFor="walkin_wa_opt" className="text-xs text-slate-700 font-medium cursor-pointer">
                  Patient opted-in to receive WhatsApp updates
                </label>
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowWalkInModal(false)}
                  className="px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition"
                >
                  Close
                </button>
                <button
                  type="submit"
                  disabled={walkInSubmitting}
                  className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center gap-1.5"
                >
                  {walkInSubmitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
                  <span>Register & Assign Token</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Printable 80mm Token Slip Modal */}
      {selectedSlip && (
        <PrintableTokenSlip
          clinicName={selectedSlip.clinicName}
          tokenNumber={selectedSlip.tokenNumber}
          appointmentDate={selectedSlip.appointmentDate}
          clinicTimezone={selectedSlip.clinicTimezone}
          onClose={() => setSelectedSlip(null)}
        />
      )}

      {/* Edit Patient Details Modal */}
      {selectedEditPatient && (
        <EditPatientModal
          appointmentId={selectedEditPatient.appointmentId}
          initialName={selectedEditPatient.name}
          initialPhone={selectedEditPatient.phone}
          token={token || ''}
          onSuccess={() => {
            fetchDashboardData(true);
            setActionNotice({ type: 'success', message: 'Patient details corrected successfully.' });
          }}
          onClose={() => setSelectedEditPatient(null)}
        />
      )}

    </div>
  );
};
