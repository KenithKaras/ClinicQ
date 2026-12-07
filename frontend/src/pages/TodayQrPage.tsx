import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { api } from '../lib/api';
import { QRCodeSVG } from 'qrcode.react';
import { 
  Printer, 
  Maximize2, 
  Minimize2, 
  Calendar, 
  Building2, 
  Loader2, 
  ShieldCheck, 
  Sparkles,
  ArrowLeft
} from 'lucide-react';
import { Link } from 'react-router-dom';

export const TodayQrPage: React.FC = () => {
  const { token, role, clinic } = useAuth();
  const [qrData, setQrData] = useState<{
    clinic_name: string;
    slug: string;
    date: string;
    timezone: string;
    daily_token: string;
    booking_url: string;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isFullScreen, setIsFullScreen] = useState(false);

  useEffect(() => {
    const fetchQr = async () => {
      if (!token) return;
      try {
        setLoading(false);
        const data = await api.getTodayQr(token);
        setQrData(data);
      } catch (err: any) {
        setError(err.message || "Failed to load today's QR code.");
      } finally {
        setLoading(false);
      }
    };
    fetchQr();
  }, [token]);

  const handlePrint = () => {
    window.print();
  };

  const toggleFullScreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().then(() => {
        setIsFullScreen(true);
      }).catch(() => {
        setIsFullScreen(!isFullScreen);
      });
    } else {
      if (document.exitFullscreen) {
        document.exitFullscreen();
        setIsFullScreen(false);
      }
    }
  };

  useEffect(() => {
    const onFsChange = () => {
      setIsFullScreen(!!document.fullscreenElement);
    };
    document.addEventListener('fullscreenchange', onFsChange);
    return () => document.removeEventListener('fullscreenchange', onFsChange);
  }, []);

  const backLink = role === 'owner' ? '/doctor/dashboard' : '/reception/dashboard';

  if (loading) {
    return (
      <div className="min-h-[70vh] flex flex-col items-center justify-center gap-3">
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin" />
        <p className="text-sm text-slate-500 font-medium">Generating today's secure QR code...</p>
      </div>
    );
  }

  if (error || !qrData) {
    return (
      <div className="max-w-md mx-auto my-12 p-6 bg-white rounded-2xl border border-red-200 text-center">
        <p className="text-sm text-red-600 mb-4">{error || "Could not retrieve clinic QR."}</p>
        <Link to={backLink} className="text-xs font-semibold text-teal-600 hover:underline">
          &larr; Back to Dashboard
        </Link>
      </div>
    );
  }

  const formattedDate = new Date(qrData.date).toLocaleDateString('en-IN', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });

  return (
    <div className={`py-8 px-4 sm:px-6 lg:px-8 max-w-4xl mx-auto ${isFullScreen ? 'fixed inset-0 z-50 bg-white flex flex-col items-center justify-center p-8' : ''}`}>
      {/* Top Bar (Hidden on Print & in Fullscreen) */}
      {!isFullScreen && (
        <div className="no-print mb-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <Link
            to={backLink}
            className="inline-flex items-center gap-2 text-xs font-semibold text-slate-500 hover:text-teal-600 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Dashboard
          </Link>

          <div className="flex items-center gap-3">
            <button
              onClick={toggleFullScreen}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm transition"
              title="Show full screen on tablet / counter monitor"
            >
              <Maximize2 className="w-4 h-4 text-slate-500" />
              Show Full Screen
            </button>

            <button
              onClick={handlePrint}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-md shadow-teal-600/20 transition"
            >
              <Printer className="w-4 h-4" />
              Print A4 Poster
            </button>
          </div>
        </div>
      )}

      {/* Fullscreen Exit Control */}
      {isFullScreen && (
        <button
          onClick={toggleFullScreen}
          className="no-print absolute top-6 right-6 inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 text-white text-xs font-semibold hover:bg-slate-700 transition"
        >
          <Minimize2 className="w-4 h-4" />
          Exit Full Screen
        </button>
      )}

      {/* Main Printable / Display Card */}
      <div className={`print-poster bg-white rounded-3xl border border-slate-200/90 shadow-sm p-8 sm:p-12 text-center flex flex-col items-center justify-center ${isFullScreen ? 'border-none shadow-none max-w-xl' : 'max-w-xl mx-auto'}`}>
        {/* Clinic Name Header */}
        <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-teal-50 border border-teal-200 text-teal-700 text-xs font-semibold uppercase tracking-wider mb-4">
          <ShieldCheck className="w-3.5 h-3.5" />
          Today's Patient Check-In
        </div>

        <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
          {qrData.clinic_name}
        </h1>

        <p className="mt-2 text-sm text-slate-500 flex items-center justify-center gap-2">
          <Calendar className="w-4 h-4 text-teal-600" />
          <span>{formattedDate}</span>
        </p>

        {/* QR Code Container */}
        <div className="my-8 p-6 bg-white border-2 border-dashed border-teal-500/30 rounded-3xl shadow-inner flex items-center justify-center">
          <QRCodeSVG
            value={qrData.booking_url}
            size={isFullScreen ? 340 : 260}
            level="H"
            includeMargin={true}
            className="w-auto h-auto max-w-full"
          />
        </div>

        {/* Instructions */}
        <div className="space-y-1.5 max-w-sm">
          <h2 className="text-lg font-bold text-slate-800">
            Scan with your phone camera
          </h2>
          <p className="text-xs text-slate-500 leading-relaxed">
            Scan to book your appointment token. No login required. You will receive a live token on your phone.
          </p>
        </div>

        {/* Poster Footer */}
        <div className="mt-8 pt-6 border-t border-slate-100 w-full flex items-center justify-between text-[11px] text-slate-400">
          <span>Clinic<strong className="text-teal-600 font-bold">Q</strong> Smart Queue System</span>
          <span className="font-mono text-[10px] text-slate-300">Daily Token Valid</span>
        </div>
      </div>

      {/* Print Specific CSS */}
      <style>{`
        @media print {
          body {
            background: white !important;
            margin: 0 !important;
            padding: 0 !important;
          }
          header, nav, .no-print {
            display: none !important;
          }
          .print-poster {
            border: none !important;
            box-shadow: none !important;
            padding: 2rem 1rem !important;
            width: 100% !important;
            max-width: 100% !important;
            height: 95vh !important;
            display: flex !important;
            flex-direction: column !important;
            justify-content: center !important;
            align-items: center !important;
          }
        }
      `}</style>
    </div>
  );
};
