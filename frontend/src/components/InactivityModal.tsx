import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

interface InactivityModalProps {
  customTimeoutMinutes?: number;
}

export const InactivityModal: React.FC<InactivityModalProps> = ({ customTimeoutMinutes }) => {
  const { user, profile, clinic, logout } = useAuth();
  const navigate = useNavigate();

  const [showWarning, setShowWarning] = useState<boolean>(false);
  const [secondsRemaining, setSecondsRemaining] = useState<number>(60);

  const lastActivityRef = useRef<number>(Date.now());
  const warningTimerRef = useRef<any>(null);
  const countdownIntervalRef = useRef<any>(null);

  // Compute timeout in minutes:
  // Owner: 60 minutes
  // Receptionist: customTimeoutMinutes || clinic?.receptionist_idle_minutes || 120 minutes
  const getTimeoutMinutes = useCallback((): number => {
    if (profile?.role === 'owner') {
      return 60;
    }
    return customTimeoutMinutes || clinic?.receptionist_idle_minutes || 120;
  }, [profile?.role, customTimeoutMinutes, clinic?.receptionist_idle_minutes]);

  const resetActivity = useCallback(() => {
    lastActivityRef.current = Date.now();
    if (showWarning) {
      setShowWarning(false);
      setSecondsRemaining(60);
      if (countdownIntervalRef.current) {
        clearInterval(countdownIntervalRef.current);
      }
    }
  }, [showWarning]);

  // Handle immediate logout
  const performLogout = useCallback(async () => {
    if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current);
    if (warningTimerRef.current) clearTimeout(warningTimerRef.current);
    setShowWarning(false);
    try {
      await logout();
    } catch (e) {
      console.warn('Logout error:', e);
    }
    navigate('/login?reason=inactivity');
  }, [logout, navigate]);

  useEffect(() => {
    if (!user) return;

    const timeoutMinutes = getTimeoutMinutes();
    const timeoutMs = timeoutMinutes * 60 * 1000;
    const warningLeadMs = 60 * 1000; // 60 seconds warning before logout
    const warningTriggerMs = Math.max(0, timeoutMs - warningLeadMs);

    // Event listeners to detect activity
    const activityEvents = ['mousemove', 'mousedown', 'keydown', 'touchstart', 'scroll'];
    const handleActivity = () => {
      // If warning is not visible, bump last activity
      if (!showWarning) {
        lastActivityRef.current = Date.now();
      }
    };

    activityEvents.forEach((evt) => window.addEventListener(evt, handleActivity, { passive: true }));

    // Periodic checker
    const checkInterval = setInterval(() => {
      const now = Date.now();
      const elapsed = now - lastActivityRef.current;

      if (elapsed >= timeoutMs) {
        // Time expired
        performLogout();
      } else if (elapsed >= warningTriggerMs && !showWarning) {
        // Show warning modal
        setShowWarning(true);
        const remainingSec = Math.max(1, Math.round((timeoutMs - elapsed) / 1000));
        setSecondsRemaining(remainingSec);

        if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current);
        countdownIntervalRef.current = setInterval(() => {
          setSecondsRemaining((prev) => {
            if (prev <= 1) {
              clearInterval(countdownIntervalRef.current);
              performLogout();
              return 0;
            }
            return prev - 1;
          });
        }, 1000);
      }
    }, 5000);

    return () => {
      activityEvents.forEach((evt) => window.removeEventListener(evt, handleActivity));
      clearInterval(checkInterval);
      if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current);
    };
  }, [user, getTimeoutMinutes, showWarning, performLogout]);

  if (!showWarning) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="inactivity-title"
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in"
    >
      <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200 text-center">
        <div className="w-14 h-14 bg-amber-100 rounded-full flex items-center justify-center mx-auto mb-4 text-amber-600">
          <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
        </div>

        <h3 id="inactivity-title" className="text-xl font-bold text-slate-800 mb-2">
          Inactivity Warning
        </h3>

        <p className="text-slate-600 text-sm mb-6 leading-relaxed">
          You have been inactive for a while. To protect patient data, you will be automatically logged out in{' '}
          <span className="font-bold text-amber-700 text-lg tabular-nums">{secondsRemaining}</span> seconds.
        </p>

        <div className="flex flex-col sm:flex-row gap-3">
          <button
            onClick={resetActivity}
            className="flex-1 bg-teal-600 hover:bg-teal-700 active:bg-teal-800 text-white font-semibold py-3 px-4 rounded-xl shadow-md transition min-h-[44px] flex items-center justify-center"
          >
            Stay Signed In
          </button>
          <button
            onClick={performLogout}
            className="flex-1 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold py-3 px-4 rounded-xl transition min-h-[44px] flex items-center justify-center"
          >
            Log Out Now
          </button>
        </div>
      </div>
    </div>
  );
};
