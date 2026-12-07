import React, { useState, useEffect } from 'react';
import { useParams, useSearchParams, useNavigate, Link } from 'react-router-dom';
import { api } from '../lib/api';
import { 
  Building2, 
  MapPin, 
  User, 
  Phone, 
  FileText, 
  Loader2, 
  AlertCircle, 
  CheckCircle2, 
  QrCode, 
  ArrowRight,
  ShieldCheck,
  Clock
} from 'lucide-react';

export const PatientBookingPage: React.FC = () => {
  const { slug } = useParams<{ slug: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const qrToken = searchParams.get('t') || '';

  const [validating, setValidating] = useState(true);
  const [isValid, setIsValid] = useState<boolean | null>(null);
  const [clinic, setClinic] = useState<any>(null);
  const [existingAccessToken, setExistingAccessToken] = useState<string | null>(null);

  // Form State
  const [name, setName] = useState('');
  const [phoneDigits, setPhoneDigits] = useState('');
  const [reason, setReason] = useState('');
  const [whatsappOptIn, setWhatsappOptIn] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [bookingSuccess, setBookingSuccess] = useState<{ accessToken: string } | null>(null);

  // Check localStorage for previously saved active booking for this clinic
  useEffect(() => {
    if (slug) {
      const savedToken = localStorage.getItem(`clinicq_active_booking_${slug}`);
      if (savedToken) {
        setExistingAccessToken(savedToken);
      }
    }
  }, [slug]);

  // Validate QR token on mount
  useEffect(() => {
    if (!slug) return;

    const validate = async () => {
      try {
        setValidating(true);
        const res = await api.validateQrToken(slug, qrToken);
        setIsValid(res.valid);
        setClinic(res.clinic);
      } catch (err: any) {
        console.error('QR Validation failed:', err);
        setIsValid(false);
      } finally {
        setValidating(false);
      }
    };

    validate();
  }, [slug, qrToken]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!slug || !qrToken) return;

    setFormError(null);

    // Validate 10-digit Indian phone
    const cleanedDigits = phoneDigits.replace(/\D/g, '');
    if (!/^[6-9]\d{9}$/.test(cleanedDigits)) {
      setFormError('Please enter a valid 10-digit Indian mobile number.');
      return;
    }

    setSubmitting(true);

    try {
      const res = await api.createBooking({
        slug,
        qr_token: qrToken,
        name: name.trim(),
        phone: cleanedDigits,
        reason: reason.trim(),
        whatsapp_opt_in: whatsappOptIn,
      });

      // Save access_token in localStorage so returning patients can view their status
      localStorage.setItem(`clinicq_active_booking_${slug}`, res.access_token);
      setBookingSuccess({ accessToken: res.access_token });

      // Automatically redirect to status page after 2.5 seconds
      setTimeout(() => {
        navigate(`/status/${res.access_token}`);
      }, 2500);

    } catch (err: any) {
      console.error('Booking failed:', err);
      // Friendly 409 conflict or other error
      setFormError(err.message || 'Failed to submit booking. Please check your information.');
    } finally {
      setSubmitting(false);
    }
  };

  if (validating) {
    return (
      <div className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-4">
        <div className="w-12 h-12 rounded-2xl bg-teal-50 text-teal-600 flex items-center justify-center mb-3">
          <Loader2 className="w-6 h-6 animate-spin" />
        </div>
        <p className="text-sm font-semibold text-slate-700">Verifying clinic QR code...</p>
        <p className="text-xs text-slate-400 mt-1">Please keep this page open</p>
      </div>
    );
  }

  // Invalid or Expired QR Screen
  if (!isValid) {
    return (
      <div className="min-h-screen bg-slate-50 flex flex-col justify-center items-center p-4 sm:p-6">
        <div className="max-w-md w-full bg-white rounded-3xl border border-slate-200 shadow-sm p-8 text-center">
          <div className="w-16 h-16 rounded-2xl bg-amber-50 text-amber-600 flex items-center justify-center mx-auto mb-4 border border-amber-200">
            <QrCode className="w-8 h-8" />
          </div>

          <span className="text-xs font-semibold text-amber-700 bg-amber-50 px-3 py-1 rounded-full uppercase tracking-wider border border-amber-200">
            QR Token Expired or Invalid
          </span>

          <h1 className="text-2xl font-extrabold text-slate-900 mt-4 tracking-tight">
            Please scan today's QR code at the clinic
          </h1>

          {clinic && (
            <p className="mt-2 text-sm font-medium text-teal-700">
              {clinic.name}
            </p>
          )}

          <p className="mt-3 text-xs text-slate-500 leading-relaxed">
            For patient queue safety, each clinic generates a new daily QR code. Yesterday's or remote links are automatically rejected.
          </p>

          {existingAccessToken && (
            <div className="mt-6 pt-5 border-t border-slate-100">
              <p className="text-xs text-slate-600 mb-2 font-medium">Already booked today?</p>
              <Link
                to={`/status/${existingAccessToken}`}
                className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 transition"
              >
                <span>View Your Active Booking Status</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          )}
        </div>
      </div>
    );
  }

  // Booking Success Screen
  if (bookingSuccess) {
    return (
      <div className="min-h-screen bg-slate-50 flex flex-col justify-center items-center p-4 sm:p-6">
        <div className="max-w-md w-full bg-white rounded-3xl border border-teal-100 shadow-md p-8 text-center space-y-4">
          <div className="w-16 h-16 rounded-2xl bg-teal-50 text-teal-600 flex items-center justify-center mx-auto border border-teal-200">
            <CheckCircle2 className="w-8 h-8" />
          </div>

          <h2 className="text-2xl font-extrabold text-slate-900">
            Booking sent!
          </h2>

          <p className="text-sm text-slate-600 leading-relaxed">
            Please wait for the receptionist to confirm. We'll show your token here.
          </p>

          <div className="pt-2">
            <Link
              to={`/status/${bookingSuccess.accessToken}`}
              className="w-full inline-flex items-center justify-center gap-2 py-3 px-5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold shadow-md shadow-teal-600/20 transition"
            >
              <span>View My Live Status</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </div>
    );
  }

  // Valid QR - Mobile-First Booking Form
  return (
    <div className="min-h-screen bg-slate-50 flex flex-col justify-center py-6 px-4 sm:px-6">
      <div className="max-w-md w-full mx-auto space-y-4">
        {/* Returning Patient Notice if previous token saved */}
        {existingAccessToken && (
          <div className="bg-teal-50 border border-teal-200 rounded-2xl p-4 flex items-center justify-between gap-3 text-xs text-teal-800">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-teal-600 shrink-0" />
              <span>You have a saved booking from today.</span>
            </div>
            <Link
              to={`/status/${existingAccessToken}`}
              className="font-bold underline text-teal-700 shrink-0 hover:text-teal-900"
            >
              Check Status &rarr;
            </Link>
          </div>
        )}

        {/* Clinic Identity Card */}
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-sm p-5 text-left">
          <div className="flex items-center gap-2 text-xs font-semibold text-teal-600 uppercase tracking-wider mb-1">
            <ShieldCheck className="w-3.5 h-3.5" />
            Verified Clinic Check-In
          </div>
          <h1 className="text-2xl font-extrabold text-slate-900 tracking-tight">
            {clinic?.name || 'Clinic'}
          </h1>
          {clinic?.address && (
            <p className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
              <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0" />
              <span>{clinic.address}</span>
            </p>
          )}
        </div>

        {/* Booking Form Card */}
        <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 sm:p-7">
          <h2 className="text-base font-bold text-slate-900 mb-1">
            Book Today's Queue Token
          </h2>
          <p className="text-xs text-slate-500 mb-5">
            Fill in your details below to join the doctor's queue.
          </p>

          {formError && (
            <div className="mb-5 p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 flex items-start gap-3 text-xs leading-relaxed">
              <AlertCircle className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
              <div>{formError}</div>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Full Name */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Full Name *
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                <input
                  type="text"
                  required
                  maxLength={80}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Ramesh Kumar"
                  className="w-full pl-10 pr-3.5 py-2.5 text-sm rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-transparent transition"
                />
              </div>
            </div>

            {/* Mobile Number with +91 prefix */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Mobile Number *
              </label>
              <div className="flex rounded-xl border border-slate-200 overflow-hidden focus-within:ring-2 focus-within:ring-teal-500 focus-within:border-transparent transition">
                <span className="inline-flex items-center px-3.5 bg-slate-50 border-r border-slate-200 text-xs font-semibold text-slate-600 select-none">
                  +91
                </span>
                <input
                  type="tel"
                  required
                  maxLength={10}
                  value={phoneDigits}
                  onChange={(e) => setPhoneDigits(e.target.value.replace(/\D/g, ''))}
                  placeholder="98765 43210"
                  className="w-full px-3.5 py-2.5 text-sm focus:outline-none"
                />
              </div>
              <span className="block text-[11px] text-slate-400 mt-1">
                10-digit mobile number for token updates
              </span>
            </div>

            {/* Reason for Visit */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Reason for Visit (Optional)
              </label>
              <div className="relative">
                <FileText className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                <input
                  type="text"
                  maxLength={300}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g. Regular checkup, Fever, Cough"
                  className="w-full pl-10 pr-3.5 py-2.5 text-sm rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-transparent transition"
                />
              </div>
            </div>

            {/* WhatsApp Opt-in Checkbox (Unticked by default) */}
            <div className="flex items-start space-x-3 p-3 bg-teal-50/40 rounded-xl border border-teal-100/80">
              <input
                id="whatsapp_opt_in"
                type="checkbox"
                checked={whatsappOptIn}
                onChange={(e) => setWhatsappOptIn(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500 cursor-pointer"
              />
              <div className="text-xs">
                <label htmlFor="whatsapp_opt_in" className="font-semibold text-slate-800 cursor-pointer block">
                  Receive queue updates on WhatsApp
                </label>
                <p className="text-slate-500 text-[11px] mt-0.5">We will message you about this visit.</p>
              </div>
            </div>

            {/* Consent Line (User Change #9) */}
            <p className="text-[11px] text-slate-400 leading-tight pt-1">
              By booking, you agree to share these details with the clinic.
            </p>

            {/* Submit Button */}
            <button
              type="submit"
              disabled={submitting}
              className="w-full mt-4 py-3.5 px-4 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-bold text-sm shadow-md shadow-teal-600/20 transition flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Submitting Booking...</span>
                </>
              ) : (
                <span>Book My Token</span>
              )}
            </button>
          </form>
        </div>

        {/* Footer Privacy & Terms Links */}
        <div className="flex items-center justify-center gap-4 text-xs text-slate-400 pb-4">
          <Link to="/privacy" className="hover:text-slate-600 underline">Privacy Policy</Link>
          <span>•</span>
          <Link to="/terms" className="hover:text-slate-600 underline">Terms of Service</Link>
        </div>
      </div>
    </div>
  );
};
