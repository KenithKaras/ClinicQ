import React, { useState, useEffect, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import { api } from '../lib/api';
import { supabase } from '../lib/supabase';
import { enableAudio, isAudioEnabled, disableAudio, playAttentionChime } from '../lib/sound';
import { OfflineBanner } from '../components/OfflineBanner';
import { 
  Building2, 
  Clock, 
  Maximize, 
  Minimize, 
  Volume2, 
  VolumeX, 
  Users, 
  Sparkles, 
  RefreshCw, 
  Wifi, 
  WifiOff,
  AlertTriangle,
  ArrowRight
} from 'lucide-react';

interface LiveQueueData {
  clinic_id: string;
  clinic_name: string;
  clinic_slug: string;
  clinic_address?: string;
  clinic_timezone: string;
  queue_date: string;
  current_token: number;
  total_tokens_issued: number;
  waiting_count: number;
  upcoming_tokens: number[];
}

export const WaitingRoomDisplayPage: React.FC = () => {
  const { slug } = useParams<{ slug: string }>();

  const [queueData, setQueueData] = useState<LiveQueueData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reconnecting, setReconnecting] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [soundOn, setSoundOn] = useState(false);
  const [currentTime, setCurrentTime] = useState<string>('');
  const [currentDate, setCurrentDate] = useState<string>('');
  const [lastUpdated, setLastUpdated] = useState<Date | null>(new Date());

  const prevTokenRef = useRef<number>(0);
  const wakeLockRef = useRef<any>(null);

  // 1. Fetch live queue data from public backend endpoint (rate-limit friendly, zero PII)
  const fetchLiveQueue = async (isBackground = false) => {
    if (!slug) return;
    try {
      if (!isBackground) setLoading(true);
      const data: LiveQueueData = await api.getLiveQueue(slug);

      // Trigger audio chime if token has advanced
      if (prevTokenRef.current > 0 && data.current_token > prevTokenRef.current) {
        if (isAudioEnabled()) {
          playAttentionChime();
        }
      }
      prevTokenRef.current = data.current_token;

      setQueueData(data);
      setLastUpdated(new Date());
      setError(null);
      setReconnecting(false);
    } catch (err: any) {
      console.error('Failed to fetch live queue:', err);
      if (!queueData) {
        setError(err.message || 'Clinic not found or live queue unavailable.');
      } else {
        setReconnecting(true);
      }
    } finally {
      if (!isBackground) setLoading(false);
    }
  };

  // 2. Initialize screen wake-lock for Smart TV / Wall monitors
  useEffect(() => {
    const acquireWakeLock = async () => {
      try {
        if ('wakeLock' in navigator) {
          wakeLockRef.current = await (navigator as any).wakeLock.request('screen');
        }
      } catch (err) {
        console.warn('Wake lock not active:', err);
      }
    };

    acquireWakeLock();

    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        acquireWakeLock();
        fetchLiveQueue(true);
      }
    };

    document.addEventListener('visibilitychange', handleVisibility);
    return () => {
      document.removeEventListener('visibilitychange', handleVisibility);
      if (wakeLockRef.current) {
        wakeLockRef.current.release().catch(() => {});
      }
    };
  }, [slug]);

  // 3. Digital clock strictly in the clinic's timezone
  useEffect(() => {
    const tz = queueData?.clinic_timezone || 'Asia/Kolkata';

    const updateClock = () => {
      const now = new Date();
      try {
        const timeFormatter = new Intl.DateTimeFormat('en-IN', {
          timeZone: tz,
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: true,
        });
        const dateFormatter = new Intl.DateTimeFormat('en-IN', {
          timeZone: tz,
          weekday: 'long',
          day: 'numeric',
          month: 'short',
          year: 'numeric',
        });
        setCurrentTime(timeFormatter.format(now));
        setCurrentDate(dateFormatter.format(now));
      } catch (e) {
        setCurrentTime(now.toLocaleTimeString());
        setCurrentDate(now.toDateString());
      }
    };

    updateClock();
    const timer = setInterval(updateClock, 1000);
    return () => clearInterval(timer);
  }, [queueData?.clinic_timezone]);

  // 4. Reload automatically at clinic midnight
  useEffect(() => {
    if (!queueData?.clinic_timezone) return;

    try {
      const tz = queueData.clinic_timezone;
      // Get current hour/min in clinic timezone
      const now = new Date();
      const parts = new Intl.DateTimeFormat('en-US', {
        timeZone: tz,
        hour: 'numeric',
        minute: 'numeric',
        second: 'numeric',
        hourCycle: 'h23',
      }).formatToParts(now);

      const hour = parseInt(parts.find(p => p.type === 'hour')?.value || '0', 10);
      const minute = parseInt(parts.find(p => p.type === 'minute')?.value || '0', 10);
      const second = parseInt(parts.find(p => p.type === 'second')?.value || '0', 10);

      const secondsUntilMidnight = (24 * 3600) - (hour * 3600 + minute * 60 + second) + 5; // +5s buffer
      const msUntilMidnight = Math.max(secondsUntilMidnight * 1000, 10000);

      const reloadTimer = setTimeout(() => {
        window.location.reload();
      }, msUntilMidnight);

      return () => clearTimeout(reloadTimer);
    } catch (e) {
      console.warn('Midnight reload timer setup failed:', e);
    }
  }, [queueData?.clinic_timezone]);

  // 5. Initial fetch and fallback polling (every 25 seconds)
  useEffect(() => {
    fetchLiveQueue();
    const interval = setInterval(() => {
      fetchLiveQueue(true);
    }, 25000);
    return () => clearInterval(interval);
  }, [slug]);

  // 6. Supabase Realtime Subscription: listens to queue_status updates for this clinic
  useEffect(() => {
    if (!queueData?.clinic_id) return;

    const channel = supabase
      .channel(`tv-live-queue-${queueData.clinic_id}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'queue_status',
          filter: `clinic_id=eq.${queueData.clinic_id}`,
        },
        () => {
          fetchLiveQueue(true);
        }
      )
      .subscribe((status) => {
        if (status === 'SUBSCRIBED') {
          setReconnecting(false);
        } else if (status === 'CLOSED' || status === 'CHANNEL_ERROR') {
          setReconnecting(true);
        }
      });

    return () => {
      supabase.removeChannel(channel);
    };
  }, [queueData?.clinic_id]);

  // Fullscreen toggle handler
  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().then(() => setIsFullscreen(true)).catch(() => {});
    } else {
      document.exitFullscreen().then(() => setIsFullscreen(false)).catch(() => {});
    }
  };

  // Sound toggle handler
  const handleToggleSound = () => {
    if (soundOn) {
      disableAudio();
      setSoundOn(false);
    } else {
      const ok = enableAudio();
      if (ok) {
        setSoundOn(true);
      }
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 text-white flex flex-col items-center justify-center p-6">
        <RefreshCw className="w-12 h-12 text-teal-400 animate-spin mb-4" />
        <h2 className="text-xl font-bold">Connecting to Live Queue Display...</h2>
        <p className="text-sm text-slate-400 mt-1">Configuring waiting lounge monitor</p>
      </div>
    );
  }

  if (error || !queueData) {
    return (
      <div className="min-h-screen bg-slate-900 text-white flex flex-col items-center justify-center p-6 text-center">
        <div className="w-16 h-16 rounded-3xl bg-red-500/20 text-red-400 flex items-center justify-center mb-4">
          <AlertTriangle className="w-8 h-8" />
        </div>
        <h1 className="text-2xl font-bold">Display Unavailable</h1>
        <p className="text-slate-400 text-sm max-w-md mt-2">{error}</p>
        <button
          onClick={() => fetchLiveQueue()}
          className="mt-6 px-6 py-2.5 rounded-xl bg-teal-600 text-white font-semibold hover:bg-teal-700 transition"
        >
          Try Again
        </button>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col justify-between selection:bg-teal-500 selection:text-white">
      <OfflineBanner lastUpdated={lastUpdated} onReconnect={() => fetchLiveQueue(true)} />
      
      {/* TOP BAR / CLINIC HEADER */}
      <header className="px-6 sm:px-12 py-5 border-b border-slate-800/80 bg-slate-900/40 backdrop-blur-md flex flex-wrap items-center justify-between gap-4">
        {/* Left: Clinic Identity */}
        <div>
          <div className="flex items-center gap-3">
            <span className="w-3 h-3 rounded-full bg-teal-400 animate-pulse"></span>
            <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white">
              {queueData.clinic_name}
            </h1>
          </div>
          {queueData.clinic_address && (
            <p className="text-xs sm:text-sm text-slate-400 mt-0.5">
              {queueData.clinic_address}
            </p>
          )}
        </div>

        {/* Center: Live Digital Clock in Clinic Timezone */}
        <div className="text-center">
          <div className="text-2xl sm:text-3xl font-mono font-bold tracking-wider text-teal-300">
            {currentTime}
          </div>
          <div className="text-xs text-slate-400 uppercase tracking-widest font-semibold mt-0.5">
            {currentDate}
          </div>
        </div>

        {/* Right: Controls & Status Indicator */}
        <div className="flex items-center gap-3">
          {/* Reconnecting Badge */}
          {reconnecting ? (
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-amber-500/20 text-amber-300 border border-amber-500/30 text-xs font-semibold animate-pulse">
              <WifiOff className="w-3.5 h-3.5" />
              <span>Reconnecting...</span>
            </div>
          ) : (
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-xs font-semibold">
              <span className="w-2 h-2 rounded-full bg-emerald-400"></span>
              <span>Live Queue</span>
            </div>
          )}

          {/* Sound Toggle */}
          <button
            onClick={handleToggleSound}
            className={`p-2.5 rounded-xl border transition ${
              soundOn 
                ? 'bg-teal-500/20 text-teal-300 border-teal-500/40' 
                : 'bg-slate-800/80 text-slate-400 border-slate-700 hover:text-white'
            }`}
            title={soundOn ? 'Sound chime active' : 'Click to enable audio chime for next token'}
          >
            {soundOn ? <Volume2 className="w-5 h-5" /> : <VolumeX className="w-5 h-5" />}
          </button>

          {/* Fullscreen Button */}
          <button
            onClick={toggleFullscreen}
            className="p-2.5 rounded-xl bg-slate-800/80 text-slate-400 hover:text-white border border-slate-700 transition"
            title="Toggle Fullscreen"
          >
            {isFullscreen ? <Minimize className="w-5 h-5" /> : <Maximize className="w-5 h-5" />}
          </button>
        </div>
      </header>

      {/* MAIN WAITING ROOM TV HERO SECTION */}
      <main className="flex-1 px-6 sm:px-12 py-8 max-w-7xl w-full mx-auto grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        
        {/* LEFT COLUMN: HERO NOW SERVING (Huge Font) */}
        <div className="lg:col-span-7 flex flex-col justify-center">
          <div className="relative rounded-3xl bg-gradient-to-br from-slate-900 to-slate-900/90 border-2 border-teal-500/40 p-8 sm:p-12 text-center shadow-2xl overflow-hidden">
            {/* Glowing ambient background circle */}
            <div className="absolute -top-24 -left-24 w-72 h-72 rounded-full bg-teal-500/10 blur-3xl pointer-events-none"></div>
            <div className="absolute -bottom-24 -right-24 w-72 h-72 rounded-full bg-emerald-500/10 blur-3xl pointer-events-none"></div>

            <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-teal-500/20 text-teal-300 border border-teal-500/30 text-xs sm:text-sm font-black uppercase tracking-widest mb-4">
              <Sparkles className="w-4 h-4 text-teal-400" />
              <span>Now Serving</span>
            </div>

            <div className="my-4">
              <span className="text-8xl sm:text-9xl md:text-[11rem] font-black tracking-tight text-white drop-shadow-[0_10px_25px_rgba(20,184,166,0.3)]">
                {queueData.current_token > 0 ? `#${queueData.current_token}` : '—'}
              </span>
            </div>

            <p className="text-slate-300 text-sm sm:text-base font-semibold mt-2">
              {queueData.current_token > 0
                ? "Please proceed to the doctor's consultation room"
                : "Queue is ready. Please take a seat in the waiting area."}
            </p>
          </div>
        </div>

        {/* RIGHT COLUMN: UPCOMING TOKENS LIST */}
        <div className="lg:col-span-5 flex flex-col justify-center space-y-4">
          <div className="bg-slate-900/60 rounded-3xl border border-slate-800 p-6 sm:p-7 shadow-xl">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <Users className="w-5 h-5 text-teal-400" />
                <h3 className="text-base sm:text-lg font-bold text-white uppercase tracking-wider">
                  Up Next
                </h3>
              </div>
              <span className="px-3 py-1 rounded-full bg-teal-500/20 text-teal-300 text-xs font-bold">
                {queueData.waiting_count} Waiting
              </span>
            </div>

            {/* Upcoming Tokens Grid */}
            <div className="mt-5">
              {queueData.upcoming_tokens.length > 0 ? (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  {queueData.upcoming_tokens.slice(0, 6).map((tok, idx) => (
                    <div 
                      key={tok}
                      className={`p-4 rounded-2xl text-center border transition ${
                        idx === 0 
                          ? 'bg-teal-950/60 border-teal-500/60 ring-2 ring-teal-500/30' 
                          : 'bg-slate-850 bg-slate-800/40 border-slate-700/80'
                      }`}
                    >
                      <span className="text-[10px] uppercase font-bold text-slate-400 block tracking-wider">
                        {idx === 0 ? 'Next' : `Position ${idx + 1}`}
                      </span>
                      <span className={`text-2xl sm:text-3xl font-black mt-1 block ${
                        idx === 0 ? 'text-teal-300' : 'text-slate-100'
                      }`}>
                        #{tok}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="py-12 text-center text-slate-500">
                  <p className="text-sm font-semibold">No patients waiting in queue</p>
                  <p className="text-xs text-slate-600 mt-1">New tokens will appear here automatically</p>
                </div>
              )}
            </div>

            {/* Summary Stats Bar */}
            <div className="mt-6 pt-5 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
              <div>
                <span className="block text-slate-500">Total Tokens Today</span>
                <span className="text-base font-bold text-slate-200 mt-0.5 block">
                  {queueData.total_tokens_issued}
                </span>
              </div>
              <div className="text-right">
                <span className="block text-slate-500">Privacy Mode</span>
                <span className="text-base font-bold text-teal-400 mt-0.5 block">
                  Confidential (Zero PII)
                </span>
              </div>
            </div>
          </div>
        </div>

      </main>

      {/* FOOTER */}
      <footer className="px-6 sm:px-12 py-4 border-t border-slate-800/60 bg-slate-900/30 flex items-center justify-between text-xs text-slate-500">
        <div>
          <span>ClinicQ Live Patient Flow</span>
        </div>
        <div className="flex items-center gap-2">
          <span>Auto-refreshes in realtime</span>
          <span className="w-1.5 h-1.5 rounded-full bg-teal-500"></span>
        </div>
      </footer>

    </div>
  );
};
