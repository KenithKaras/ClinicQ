import React, { useState, useEffect } from 'react';

interface OfflineBannerProps {
  lastUpdated?: Date | null;
  onReconnect?: () => void;
}

export const OfflineBanner: React.FC<OfflineBannerProps> = ({ lastUpdated, onReconnect }) => {
  const [isOnline, setIsOnline] = useState<boolean>(navigator.onLine);
  const [justReconnected, setJustReconnected] = useState<boolean>(false);
  const [isStale, setIsStale] = useState<boolean>(false);
  const [currentTime, setCurrentTime] = useState<Date>(new Date());

  useEffect(() => {
    const handleOnline = () => {
      setIsOnline(true);
      setJustReconnected(true);
      if (onReconnect) {
        onReconnect();
      }
      const timer = setTimeout(() => {
        setJustReconnected(false);
      }, 4000);
      return () => clearTimeout(timer);
    };

    const handleOffline = () => {
      setIsOnline(false);
      setJustReconnected(false);
    };

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    // Timer to update current time every 5 seconds to check staleness
    const interval = setInterval(() => {
      setCurrentTime(new Date());
    }, 5000);

    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
      clearInterval(interval);
    };
  }, [onReconnect]);

  // Check if data is stale (> 60 seconds without update)
  useEffect(() => {
    if (lastUpdated) {
      const diffSeconds = (currentTime.getTime() - lastUpdated.getTime()) / 1000;
      setIsStale(diffSeconds > 60);
    } else {
      setIsStale(false);
    }
  }, [currentTime, lastUpdated]);

  const formatTime = (d?: Date | null) => {
    if (!d) return '--:--';
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  };

  if (!isOnline) {
    return (
      <div
        role="alert"
        className="w-full bg-amber-600 text-white px-4 py-2.5 text-center text-sm font-medium shadow-md sticky top-0 z-50 flex items-center justify-center gap-2 animate-pulse"
      >
        <svg className="w-5 h-5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
        </svg>
        <span>
          <strong>Offline — Reconnecting...</strong> Action buttons are disabled. Last updated: {formatTime(lastUpdated)}
        </span>
      </div>
    );
  }

  if (justReconnected) {
    return (
      <div
        role="status"
        className="w-full bg-teal-600 text-white px-4 py-2 text-center text-sm font-medium shadow-md sticky top-0 z-50 flex items-center justify-center gap-2 transition-all duration-300"
      >
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
        </svg>
        <span>
          <strong>Connection Restored</strong> — Live queue synchronized at {formatTime(new Date())}
        </span>
      </div>
    );
  }

  if (isStale) {
    return (
      <div
        role="alert"
        className="w-full bg-amber-100 border-b border-amber-300 text-amber-900 px-4 py-2 text-center text-xs sm:text-sm font-medium flex items-center justify-center gap-2"
      >
        <span>
          Stale data: No queue updates received for over 60 seconds. Last synced: {formatTime(lastUpdated)}
        </span>
        {onReconnect && (
          <button
            onClick={onReconnect}
            className="ml-2 underline font-semibold hover:text-amber-950 focus:outline-none"
          >
            Refresh Now
          </button>
        )}
      </div>
    );
  }

  return null;
};
