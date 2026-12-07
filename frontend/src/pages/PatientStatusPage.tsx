import React, { useState, useEffect, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import { api } from '../lib/api';
import { supabase } from '../lib/supabase';
import { enableAudio, isAudioEnabled, playAttentionChime } from '../lib/sound';
import { QRCodeSVG } from 'qrcode.react';
import { OfflineBanner } from '../components/OfflineBanner';
import { 
  Building2, 
  MapPin, 
  Clock, 
  CheckCircle2, 
  AlertCircle, 
  RefreshCw, 
  Loader2, 
  HelpCircle,
  Calendar,
  Volume2,
  Bell,
  Sparkles,
  ShieldCheck,
  XCircle,
  IndianRupee,
  QrCode,
  Copy,
  Check,
  Printer,
  Smartphone,
  Banknote
} from 'lucide-react';

interface BookingStatus {
  clinic_id: string;
  patient_first_name: string;
  clinic_name: string;
  clinic_address?: string;
  clinic_timezone: string;
  status: string;
  appointment_date: string;
  friendly_status: string;
  token_number?: number;
  current_token: number;
  patients_ahead: number;
  estimated_wait_mins: number;
  estimated_wait_text: string;
  bill_amount?: number;
  upi_id?: string;
  upi_payee_name?: string;
  upi_intent_url?: string;
  upi_enabled: boolean;
  payment_claimed_method?: string;
  payment_claimed_at?: string;
  paid_at?: string;
  payment_method?: string;
  payment_reference?: string;
  claim_cleared_notice?: string;
}

export const PatientStatusPage: React.FC = () => {
  const { accessToken } = useParams<{ accessToken: string }>();

  const [statusData, setStatusData] = useState<BookingStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [alertsEnabled, setAlertsEnabled] = useState(false);
  const [wakeLockActive, setWakeLockActive] = useState(false);

  // Phase 5 UI state
  const [showQrCode, setShowQrCode] = useState(false);
  const [copiedUpi, setCopiedUpi] = useState(false);
  const [claimingPayment, setClaimingPayment] = useState(false);
  const [claimFeedback, setClaimFeedback] = useState<string | null>(null);

  // Pilot Readiness: Offline tracking & Patient Self-Cancellation
  const [lastUpdated, setLastUpdated] = useState<Date | null>(new Date());
  const [showCancelModal, setShowCancelModal] = useState<boolean>(false);
  const [cancelling, setCancelling] = useState<boolean>(false);
  const [cancelError, setCancelError] = useState<string | null>(null);

  const prevStatusRef = useRef<string | null>(null);
  const prevClaimRef = useRef<string | null>(null);
  const [claimClearedAlert, setClaimClearedAlert] = useState(false);
  const wakeLockRef = useRef<any>(null);

  // Set privacy headers (noindex, no-referrer)
  useEffect(() => {
    let robotsMeta = document.querySelector('meta[name="robots"]');
    if (!robotsMeta) {
      robotsMeta = document.createElement('meta');
      robotsMeta.setAttribute('name', 'robots');
      document.head.appendChild(robotsMeta);
    }
    robotsMeta.setAttribute('content', 'noindex, nofollow');

    let refMeta = document.querySelector('meta[name="referrer"]');
    if (!refMeta) {
      refMeta = document.createElement('meta');
      refMeta.setAttribute('name', 'referrer');
      document.head.appendChild(refMeta);
    }
    refMeta.setAttribute('content', 'no-referrer');
  }, []);

  // Fetch status from backend (keyed by access_token)
  const fetchStatus = async (isManual = false) => {
    if (!accessToken) return;
    try {
      if (isManual) setRefreshing(true);
      const data: BookingStatus = await api.getBookingStatus(accessToken);
      
      // Sound alert when entering 'In consultation'
      if (data.status === 'In consultation' && prevStatusRef.current !== 'In consultation') {
        if (isAudioEnabled()) {
          playAttentionChime();
        }
      }

      // Check if receptionist cleared a previous payment claim
      if (prevClaimRef.current && !data.payment_claimed_method && data.status === 'Done') {
        setClaimClearedAlert(true);
      }
      prevClaimRef.current = data.payment_claimed_method || null;
      prevStatusRef.current = data.status;

      setStatusData(data);
      setLastUpdated(new Date());
      setError(null);
    } catch (err: any) {
      console.error('Status fetch error:', err);
      setError(err.message || 'Booking not found or link is invalid.');
    } finally {
      setLoading(false);
      if (isManual) setRefreshing(false);
    }
  };

  const handleCancelBooking = async () => {
    if (!accessToken) return;
    setCancelling(true);
    setCancelError(null);
    try {
      await api.cancelPatientBooking(accessToken);
      setShowCancelModal(false);
      await fetchStatus(true);
    } catch (err: any) {
      setCancelError(err.message || 'Failed to cancel appointment. Please speak with reception.');
    } finally {
      setCancelling(false);
    }
  };

  // Screen Wake-Lock helper
  const requestWakeLock = async () => {
    try {
      if ('wakeLock' in navigator) {
        wakeLockRef.current = await (navigator as any).wakeLock.request('screen');
        setWakeLockActive(true);
        wakeLockRef.current.addEventListener('release', () => {
          setWakeLockActive(false);
        });
      }
    } catch (err) {
      console.warn('Wake lock not available or denied:', err);
      setWakeLockActive(false);
    }
  };

  const handleEnableAlerts = async () => {
    const audioOk = enableAudio();
    if (audioOk) {
      setAlertsEnabled(true);
    }
    await requestWakeLock();
  };

  // 1. Initial fetch & dynamic fallback polling
  // Polls every 6s while status is Done, otherwise every 20s (paused when tab hidden)
  useEffect(() => {
    fetchStatus();

    const pollInterval = statusData?.status === 'Done' ? 6000 : 20000;
    const interval = setInterval(() => {
      if (document.visibilityState === 'visible') {
        fetchStatus();
      }
    }, pollInterval);

    return () => clearInterval(interval);
  }, [accessToken, statusData?.status]);

  // 2. Refetch immediately on visibilitychange
  useEffect(() => {
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        fetchStatus();
        if (alertsEnabled && !wakeLockActive) {
          requestWakeLock();
        }
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [alertsEnabled, wakeLockActive]);

  // 3. Supabase Realtime: Version-bump triggered on appointment changes
  useEffect(() => {
    if (!statusData?.clinic_id) return;

    const channel = supabase
      .channel(`patient-queue-${statusData.clinic_id}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'queue_status',
          filter: `clinic_id=eq.${statusData.clinic_id}`,
        },
        () => {
          // Realtime version bump triggers instant refetch from backend
          fetchStatus(false);
        }
      )
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
    };
  }, [statusData?.clinic_id]);

  // Handle claiming payment method
  const handleClaimPayment = async (method: 'upi' | 'cash') => {
    if (!accessToken) return;
    setClaimingPayment(true);
    setClaimFeedback(null);
    setClaimClearedAlert(false);

    try {
      await api.claimPayment(accessToken, method);
      setClaimFeedback(method === 'upi' ? 'Flagged as paid via UPI.' : 'Flagged as paying cash at desk.');
      await fetchStatus(true);
    } catch (err: any) {
      setClaimFeedback(err.message || 'Could not record payment claim.');
    } finally {
      setClaimingPayment(false);
    }
  };

  // Copy UPI ID to clipboard
  const handleCopyUpi = () => {
    if (statusData?.upi_id) {
      navigator.clipboard.writeText(statusData.upi_id);
      setCopiedUpi(true);
      setTimeout(() => setCopiedUpi(false), 2500);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-4">
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin mb-3" />
        <p className="text-sm font-semibold text-slate-700">Connecting to live queue...</p>
      </div>
    );
  }

  // Not Found State
  if (error || !statusData) {
    return (
      <div className="min-h-screen bg-slate-50 flex flex-col justify-center items-center p-4">
        <div className="max-w-md w-full bg-white rounded-3xl border border-slate-200 shadow-sm p-8 text-center space-y-4">
          <div className="w-16 h-16 rounded-2xl bg-slate-100 text-slate-500 flex items-center justify-center mx-auto">
            <HelpCircle className="w-8 h-8" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Booking Not Found</h1>
          <p className="text-xs text-slate-500 leading-relaxed">
            We couldn't locate this appointment. The link might be expired or invalid. Please check with the clinic receptionist.
          </p>
          <div className="pt-2">
            <Link
              to="/"
              className="inline-flex items-center justify-center px-5 py-2.5 rounded-xl bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 transition"
            >
              Return Home
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const isPending = statusData.status === 'Pending';
  const isWaiting = statusData.status === 'Waiting' || statusData.status === 'Confirmed';
  const isInConsultation = statusData.status === 'In consultation';
  const isDone = statusData.status === 'Done';
  const isPaid = statusData.status === 'Paid';
  const isCancelled = statusData.status === 'Cancelled';
  const isNoShow = statusData.status === 'No-show';

  // Safety check: only render UPI intent link if it starts with upi://pay?
  const isSafeUpiLink = Boolean(statusData.upi_intent_url && statusData.upi_intent_url.startsWith('upi://pay?'));
  const isFreeConsultation = isDone && Number(statusData.bill_amount) === 0;

  return (
    <div className="min-h-screen bg-slate-50/70 flex flex-col justify-center py-6 px-4 sm:px-6">
      <OfflineBanner lastUpdated={lastUpdated} onReconnect={() => fetchStatus(true)} />
      <div className="max-w-md w-full mx-auto space-y-4">
        
        {/* Clinic Identity Card */}
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-4 sm:p-5 text-left print:border-none print:shadow-none">
          <div className="flex items-center justify-between print:hidden">
            <span className="text-[11px] font-bold text-teal-600 uppercase tracking-wider flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-teal-500 animate-pulse"></span>
              Live Patient Flow
            </span>
            <button
              onClick={() => fetchStatus(true)}
              disabled={refreshing}
              className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-teal-600 transition"
              title="Refresh status"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin text-teal-600' : ''}`} />
              <span>{refreshing ? 'Refreshing...' : 'Refresh'}</span>
            </button>
          </div>

          <h1 className="text-xl sm:text-2xl font-extrabold text-slate-900 tracking-tight mt-1">
            {statusData.clinic_name}
          </h1>

          {statusData.clinic_address && (
            <p className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
              <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0" />
              <span>{statusData.clinic_address}</span>
            </p>
          )}

          {/* Sound & Alert Permission Toggle */}
          {!isPaid && (
            <div className="mt-3 pt-3 border-t border-slate-100 flex items-center justify-between print:hidden">
              <button
                onClick={handleEnableAlerts}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  alertsEnabled 
                    ? 'bg-teal-50 text-teal-700 border border-teal-200' 
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {alertsEnabled ? (
                  <>
                    <Volume2 className="w-3.5 h-3.5 text-teal-600" />
                    <span>Alerts Enabled</span>
                  </>
                ) : (
                  <>
                    <Bell className="w-3.5 h-3.5 text-slate-500" />
                    <span>Enable Chime</span>
                  </>
                )}
              </button>

              {wakeLockActive && (
                <span className="text-[10px] text-teal-600 font-medium">
                  Screen Awake
                </span>
              )}
            </div>
          )}
        </div>

        {/* HERO CALL-IN CARD: When Patient is IN CONSULTATION */}
        {isInConsultation && (
          <div className="bg-gradient-to-br from-teal-600 to-emerald-700 rounded-3xl p-6 text-white text-center shadow-lg space-y-3">
            <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-white/20 backdrop-blur-sm mx-auto">
              <Sparkles className="w-8 h-8 text-white" />
            </div>
            <h2 className="text-2xl font-black tracking-tight">IT'S YOUR TURN!</h2>
            <p className="text-teal-100 text-xs sm:text-sm font-medium leading-relaxed max-w-xs mx-auto">
              The doctor is ready for you in the consultation room. Please proceed inside now.
            </p>
            {statusData.token_number && (
              <div className="inline-block px-4 py-1.5 rounded-xl bg-white text-teal-800 text-sm font-black shadow-sm">
                Token #{statusData.token_number}
              </div>
            )}
          </div>
        )}

        {/* PHASE 5: BILLING / PAYMENT SETTLEMENT CARD (When Status is DONE and UNPAID) */}
        {isDone && (
          <div className="bg-white rounded-3xl border border-teal-200/90 shadow-md p-6 text-center space-y-5">
            {/* Free Consultation Flow */}
            {isFreeConsultation ? (
              <div className="space-y-3 py-2">
                <div className="w-14 h-14 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto border border-emerald-200">
                  <CheckCircle2 className="w-7 h-7" />
                </div>
                <h3 className="text-lg font-extrabold text-slate-800">
                  Consultation Completed
                </h3>
                <div className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-emerald-50 text-emerald-700 text-xs font-bold border border-emerald-200">
                  <span>No payment needed (Free consultation)</span>
                </div>
                <p className="text-xs text-slate-500 max-w-xs mx-auto mt-2">
                  Please proceed to the reception desk to collect your prescription.
                </p>
              </div>
            ) : (
              <>
                {/* Consultation Fee Header */}
                <div className="space-y-1">
                  <span className="text-xs font-bold uppercase tracking-wider text-teal-600">
                    Consultation Completed
                  </span>
                  <div className="flex items-center justify-center gap-1 text-slate-900 mt-1">
                    <span className="text-2xl font-bold text-slate-400">₹</span>
                    <span className="text-4xl sm:text-5xl font-black tracking-tight">
                      {statusData.bill_amount ? statusData.bill_amount.toFixed(2) : '0.00'}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500">
                    Token #{statusData.token_number} &bull; {statusData.patient_first_name}
                  </p>
                </div>

                {/* "Payment Not Received" Alert from Receptionist */}
                {claimClearedAlert && (
                  <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-amber-800 text-xs text-left flex items-start gap-2.5">
                    <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-bold">Payment Not Received</p>
                      <p className="text-[11px] text-amber-700 mt-0.5 leading-relaxed">
                        Reception did not receive your payment. Please verify the transaction on your phone or pay cash at the desk.
                      </p>
                    </div>
                  </div>
                )}

                {/* Claim Feedback Toast */}
                {claimFeedback && (
                  <div className="p-3 rounded-xl bg-teal-50 border border-teal-200 text-teal-800 text-xs font-medium">
                    {claimFeedback}
                  </div>
                )}

                {/* Patient Flagged Claim Indicator */}
                {statusData.payment_claimed_method && (
                  <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 text-left space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-500 font-medium">Payment Status:</span>
                      <span className="font-bold text-teal-700 uppercase">
                        {statusData.payment_claimed_method === 'upi' ? 'UPI Claimed' : 'Cash at Desk'}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500 leading-relaxed">
                      Please wait for the receptionist to verify. Once verified, your digital receipt will appear here.
                    </p>
                  </div>
                )}

                {/* PAYMENT OPTIONS: UPI vs CASH */}
                <div className="space-y-3 pt-2">
                  {/* OPTION 1: Pay via UPI App (Rendered only if URI starts with upi://pay?) */}
                  {statusData.upi_enabled && isSafeUpiLink ? (
                    <div className="space-y-2.5">
                      <a
                        href={statusData.upi_intent_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="w-full flex items-center justify-center gap-2 px-6 py-4 rounded-2xl bg-teal-600 hover:bg-teal-700 text-white font-extrabold text-sm shadow-md transition"
                      >
                        <Smartphone className="w-4 h-4" />
                        <span>Pay via UPI App</span>
                      </a>

                      {/* Payee Safety Check Notice */}
                      {statusData.upi_payee_name && (
                        <p className="text-[11px] text-slate-500">
                          You will pay: <strong className="text-slate-800 font-semibold">{statusData.upi_payee_name}</strong>
                        </p>
                      )}

                      {/* "I've paid by UPI" Confirmation Action */}
                      <button
                        onClick={() => handleClaimPayment('upi')}
                        disabled={claimingPayment || statusData.payment_claimed_method === 'upi'}
                        className="w-full py-2.5 px-4 rounded-xl border border-teal-200 bg-teal-50/60 hover:bg-teal-100 text-teal-800 text-xs font-semibold transition"
                      >
                        {statusData.payment_claimed_method === 'upi'
                          ? "✓ Marked: I've paid by UPI"
                          : "I've completed UPI payment"}
                      </button>

                      {/* Fallbacks: Copy UPI ID & Scan QR */}
                      <div className="pt-2 flex items-center justify-center gap-4 text-xs">
                        <button
                          onClick={handleCopyUpi}
                          className="inline-flex items-center gap-1.5 text-slate-500 hover:text-teal-600 transition"
                        >
                          {copiedUpi ? <Check className="w-3.5 h-3.5 text-teal-600" /> : <Copy className="w-3.5 h-3.5" />}
                          <span>{copiedUpi ? 'Copied UPI ID!' : 'Copy UPI ID'}</span>
                        </button>
                        <span className="text-slate-300">&bull;</span>
                        <button
                          onClick={() => setShowQrCode(!showQrCode)}
                          className="inline-flex items-center gap-1.5 text-slate-500 hover:text-teal-600 transition"
                        >
                          <QrCode className="w-3.5 h-3.5" />
                          <span>{showQrCode ? 'Hide QR' : 'Scan QR'}</span>
                        </button>
                      </div>

                      {/* Fallback QR Code Drawer */}
                      {showQrCode && statusData.upi_intent_url && (
                        <div className="mt-3 p-4 bg-slate-50 rounded-2xl border border-slate-200 flex flex-col items-center justify-center space-y-2 animate-fade-in">
                          <div className="p-3 bg-white rounded-xl shadow-sm border border-slate-200">
                            <QRCodeSVG
                              value={statusData.upi_intent_url}
                              size={160}
                              level="M"
                              includeMargin={false}
                            />
                          </div>
                          <p className="text-[11px] text-slate-500">
                            Scan with Google Pay, PhonePe, Paytm, or BHIM
                          </p>
                          <code className="text-[10px] text-slate-600 font-mono bg-white px-2 py-0.5 rounded border border-slate-200">
                            {statusData.upi_id}
                          </code>
                        </div>
                      )}
                    </div>
                  ) : null}

                  {/* OPTION 2: Pay Cash at Reception */}
                  <div className="pt-2 border-t border-slate-100">
                    <button
                      onClick={() => handleClaimPayment('cash')}
                      disabled={claimingPayment || statusData.payment_claimed_method === 'cash'}
                      className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm transition"
                    >
                      <Banknote className="w-4 h-4 text-slate-500" />
                      <span>
                        {statusData.payment_claimed_method === 'cash'
                          ? "✓ Flagged: Paying Cash at Desk"
                          : "Pay Cash at Reception"}
                      </span>
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        )}

        {/* PHASE 5: DIGITAL RECEIPT CARD (When Status is PAID) */}
        {isPaid && (
          <div className="bg-white rounded-3xl border border-emerald-200 shadow-md p-6 text-center space-y-5 print:shadow-none print:border-none">
            {/* Success Stamp */}
            <div className="space-y-2">
              <div className="w-14 h-14 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto border border-emerald-200">
                <CheckCircle2 className="w-8 h-8" />
              </div>
              <span className="inline-block px-3 py-1 rounded-full bg-emerald-100 text-emerald-800 text-[11px] font-black tracking-widest uppercase">
                PAID IN FULL
              </span>
              <h2 className="text-xl font-extrabold text-slate-900 tracking-tight">
                Payment Receipt
              </h2>
            </div>

            {/* Itemized Receipt Details */}
            <div className="bg-slate-50 rounded-2xl p-4 border border-slate-200/80 text-left space-y-3 text-xs">
              <div className="flex justify-between items-center pb-2 border-b border-slate-200">
                <span className="text-slate-500">Clinic</span>
                <span className="font-bold text-slate-800">{statusData.clinic_name}</span>
              </div>
              <div className="flex justify-between items-center pb-2 border-b border-slate-200">
                <span className="text-slate-500">Patient</span>
                <span className="font-semibold text-slate-800">{statusData.patient_first_name}</span>
              </div>
              <div className="flex justify-between items-center pb-2 border-b border-slate-200">
                <span className="text-slate-500">Queue Token</span>
                <span className="font-bold text-teal-700">#{statusData.token_number}</span>
              </div>
              <div className="flex justify-between items-center pb-2 border-b border-slate-200">
                <span className="text-slate-500">Date & Time</span>
                <span className="text-slate-700 font-mono text-[11px]">
                  {statusData.paid_at 
                    ? new Date(statusData.paid_at).toLocaleString('en-IN', { timeZone: statusData.clinic_timezone })
                    : statusData.appointment_date}
                </span>
              </div>
              <div className="flex justify-between items-center pb-2 border-b border-slate-200">
                <span className="text-slate-500">Payment Method</span>
                <span className="font-bold text-slate-800 uppercase">
                  {statusData.payment_method || 'CASH'}
                </span>
              </div>
              {statusData.payment_reference && (
                <div className="flex justify-between items-center pb-2 border-b border-slate-200">
                  <span className="text-slate-500">Reference / Note</span>
                  <span className="font-mono text-slate-700 text-[11px]">{statusData.payment_reference}</span>
                </div>
              )}
              <div className="flex justify-between items-center pt-1 text-sm">
                <span className="font-bold text-slate-800">Total Amount</span>
                <span className="font-black text-slate-900 text-base">
                  ₹{statusData.bill_amount ? statusData.bill_amount.toFixed(2) : '0.00'}
                </span>
              </div>
            </div>

            {/* Print Receipt Action */}
            <div className="pt-2 print:hidden">
              <button
                onClick={() => window.print()}
                className="w-full inline-flex items-center justify-center gap-2 py-3 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold shadow-sm transition"
              >
                <Printer className="w-4 h-4" />
                <span>Print / Save Receipt</span>
              </button>
            </div>
          </div>
        )}

        {/* DUAL QUEUE HERO STATS (Waiting / Active Phase) */}
        {!isCancelled && !isDone && !isPaid && (
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-4 text-center">
              <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">
                Now Serving
              </span>
              <div className="mt-1 flex items-center justify-center">
                <span className="text-3xl sm:text-4xl font-black text-slate-900 tracking-tight">
                  {statusData.current_token > 0 ? `#${statusData.current_token}` : '—'}
                </span>
              </div>
              <span className="text-[10px] text-slate-400 mt-1 block">
                {statusData.current_token > 0 ? 'Inside Dr. room' : 'Consultations starting'}
              </span>
            </div>

            <div className={`rounded-2xl border shadow-sm p-4 text-center ${
              statusData.token_number 
                ? 'bg-teal-50/50 border-teal-200' 
                : 'bg-white border-slate-200/90'
            }`}>
              <span className="text-[11px] font-bold text-teal-700 uppercase tracking-wider block">
                Your Token
              </span>
              <div className="mt-1 flex items-center justify-center">
                <span className="text-3xl sm:text-4xl font-black text-teal-600 tracking-tight">
                  {statusData.token_number ? `#${statusData.token_number}` : 'Pending'}
                </span>
              </div>
              <span className="text-[10px] text-teal-700/80 mt-1 block">
                {statusData.token_number ? `For ${statusData.patient_first_name}` : 'Awaiting confirm'}
              </span>
            </div>
          </div>
        )}

        {/* QUEUE POSITION & DYNAMIC WAIT TIME BANNER */}
        {isWaiting && (
          <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-4 sm:p-5 space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-500 font-medium">Queue Position</span>
              <span className="font-bold text-teal-600">
                {statusData.patients_ahead === 0 ? "You're Next!" : `${statusData.patients_ahead} patient${statusData.patients_ahead > 1 ? 's' : ''} ahead`}
              </span>
            </div>

            {statusData.estimated_wait_text && (
              <div className="flex items-center justify-between text-xs pt-2 border-t border-slate-100">
                <span className="text-slate-500 flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-slate-400" />
                  Estimated Wait
                </span>
                <span className="font-bold text-slate-800">
                  {statusData.estimated_wait_text}
                </span>
              </div>
            )}
          </div>
        )}

        {/* MULTI-STAGE PROGRESS STEPPER */}
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-5 space-y-4 print:hidden">
          <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider">
            Appointment Progress
          </h3>

          {!isCancelled && !isNoShow && (
            <div className="relative pl-6 space-y-5 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
              {/* Step 1: Booked */}
              <div className="relative flex items-start gap-3">
                <div className="absolute -left-6 mt-0.5 w-5 h-5 rounded-full bg-teal-600 text-white flex items-center justify-center ring-4 ring-white">
                  <CheckCircle2 className="w-3 h-3" />
                </div>
                <div>
                  <p className="text-xs font-bold text-slate-800">Booking Requested</p>
                  <p className="text-[11px] text-slate-400">Request received by clinic</p>
                </div>
              </div>

              {/* Step 2: Confirmed with Token */}
              <div className="relative flex items-start gap-3">
                <div className={`absolute -left-6 mt-0.5 w-5 h-5 rounded-full flex items-center justify-center ring-4 ring-white ${
                  !isPending ? 'bg-teal-600 text-white' : 'bg-slate-200 text-slate-400'
                }`}>
                  {!isPending ? <CheckCircle2 className="w-3 h-3" /> : <span className="w-2 h-2 rounded-full bg-slate-400"></span>}
                </div>
                <div>
                  <p className={`text-xs font-bold ${!isPending ? 'text-slate-800' : 'text-slate-400'}`}>
                    Token Issued
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {statusData.token_number ? `Token #${statusData.token_number}` : 'Waiting for receptionist'}
                  </p>
                </div>
              </div>

              {/* Step 3: In Consultation */}
              <div className="relative flex items-start gap-3">
                <div className={`absolute -left-6 mt-0.5 w-5 h-5 rounded-full flex items-center justify-center ring-4 ring-white ${
                  isInConsultation || isDone || isPaid ? 'bg-teal-600 text-white' : 'bg-slate-200 text-slate-400'
                }`}>
                  {isInConsultation ? (
                    <span className="w-2 h-2 rounded-full bg-white animate-ping"></span>
                  ) : isDone || isPaid ? (
                    <CheckCircle2 className="w-3 h-3" />
                  ) : (
                    <span className="w-2 h-2 rounded-full bg-slate-400"></span>
                  )}
                </div>
                <div>
                  <p className={`text-xs font-bold ${isInConsultation || isDone || isPaid ? 'text-slate-800' : 'text-slate-400'}`}>
                    Consultation
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {isInConsultation ? 'With Doctor now' : isDone || isPaid ? 'Completed' : 'Waiting in line'}
                  </p>
                </div>
              </div>

              {/* Step 4: Done / Paid */}
              <div className="relative flex items-start gap-3">
                <div className={`absolute -left-6 mt-0.5 w-5 h-5 rounded-full flex items-center justify-center ring-4 ring-white ${
                  isPaid ? 'bg-emerald-600 text-white' : isDone ? 'bg-teal-600 text-white' : 'bg-slate-200 text-slate-400'
                }`}>
                  {isPaid ? <CheckCircle2 className="w-3 h-3" /> : isDone ? <CheckCircle2 className="w-3 h-3" /> : <span className="w-2 h-2 rounded-full bg-slate-400"></span>}
                </div>
                <div>
                  <p className={`text-xs font-bold ${isPaid ? 'text-emerald-700' : isDone ? 'text-slate-800' : 'text-slate-400'}`}>
                    {isPaid ? 'Payment Complete & Billed' : isDone ? 'Awaiting Payment' : 'Settlement'}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {isPaid ? 'Receipt issued' : isDone ? 'Pending billing record' : 'Final step'}
                  </p>
                </div>
              </div>
            </div>
          )}

          {isCancelled && (
            <div className="bg-red-50 rounded-xl p-4 border border-red-200 text-left space-y-2">
              <div className="flex items-center gap-2 text-red-700 font-bold text-xs">
                <XCircle className="w-4 h-4" />
                <span>Appointment Cancelled</span>
              </div>
              <p className="text-xs text-red-600 leading-relaxed">
                This booking has been cancelled. If you believe this is an error, please scan today's QR code again or contact the reception desk.
              </p>
            </div>
          )}

          {isNoShow && (
            <div className="bg-amber-50 rounded-xl p-4 border border-amber-200 text-left space-y-2">
              <div className="flex items-center gap-2 text-amber-800 font-bold text-xs">
                <AlertCircle className="w-4 h-4" />
                <span>Marked as No-Show</span>
              </div>
              <p className="text-xs text-amber-700 leading-relaxed">
                You were marked as no-show when your token #{statusData.token_number} was called. Please speak with the receptionist to re-queue your turn.
              </p>
            </div>
          )}

          <div className="bg-slate-50 rounded-xl p-3 border border-slate-100 text-xs text-slate-600 leading-relaxed">
            {statusData.friendly_status}
          </div>

          {/* Patient Self-Cancel Button (Pending or Waiting only) */}
          {(statusData.status === 'Pending' || statusData.status === 'Waiting') && (
            <div className="pt-2 border-t border-slate-100 flex justify-center">
              <button
                onClick={() => setShowCancelModal(true)}
                className="text-xs text-rose-600 hover:text-rose-700 font-semibold py-2 px-4 rounded-xl border border-rose-200 hover:bg-rose-50 transition min-h-[44px] flex items-center gap-1.5"
              >
                <span>Cancel my token</span>
              </button>
            </div>
          )}
        </div>

        {/* Cancel Confirmation Modal */}
        {showCancelModal && (
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="cancel-token-title"
            className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in"
          >
            <div className="bg-white rounded-2xl max-w-sm w-full p-6 shadow-2xl border border-slate-200 text-center">
              <div className="w-12 h-12 bg-rose-100 rounded-full flex items-center justify-center mx-auto mb-3 text-rose-600">
                <AlertCircle className="w-6 h-6" />
              </div>
              <h3 id="cancel-token-title" className="text-lg font-bold text-slate-800 mb-1">
                Cancel Your Token?
              </h3>
              <p className="text-xs text-slate-600 mb-4 leading-relaxed">
                Are you sure you want to cancel your appointment? You will lose your spot in line (
                {statusData.token_number ? `Token #${statusData.token_number}` : 'Pending Confirmation'}
                ).
              </p>

              {cancelError && (
                <div className="mb-3 p-2.5 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 text-left">
                  {cancelError}
                </div>
              )}

              <div className="flex gap-2">
                <button
                  onClick={handleCancelBooking}
                  disabled={cancelling}
                  className="flex-1 bg-rose-600 hover:bg-rose-700 active:bg-rose-800 text-white font-semibold py-2.5 px-3 rounded-xl transition min-h-[44px] flex items-center justify-center gap-1 text-xs disabled:opacity-50"
                >
                  {cancelling ? 'Cancelling...' : 'Yes, Cancel Token'}
                </button>
                <button
                  onClick={() => setShowCancelModal(false)}
                  disabled={cancelling}
                  className="flex-1 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold py-2.5 px-3 rounded-xl transition min-h-[44px] flex items-center justify-center text-xs"
                >
                  Keep My Spot
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Footer info & Auto-refresh status */}
        <div className="flex items-center justify-between text-[11px] text-slate-400 px-2 print:hidden">
          <span className="flex items-center gap-1">
            <Calendar className="w-3 h-3" />
            {statusData.appointment_date}
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-teal-500 animate-ping"></span>
            Realtime Connected
          </span>
        </div>

      </div>
    </div>
  );
};
