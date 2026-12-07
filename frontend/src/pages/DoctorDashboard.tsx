import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../lib/api';
import { supabase } from '../lib/supabase';
import { StaffMember } from '../types';
import { 
  Building2, 
  Users, 
  Clock, 
  ShieldCheck, 
  Plus, 
  Loader2, 
  Mail, 
  Lock, 
  Phone, 
  UserPlus, 
  AlertCircle, 
  CheckCircle2, 
  QrCode, 
  PhoneCall, 
  IndianRupee, 
  Activity, 
  Calendar,
  Sparkles,
  Edit3,
  Tv,
  Smartphone,
  Settings,
  TrendingUp,
  RotateCcw,
  AlertTriangle,
  Receipt,
  Banknote,
  UserCheck,
  UserX,
  KeyRound,
  Bell,
  Send,
  RefreshCw
} from 'lucide-react';
import { OfflineBanner } from '../components/OfflineBanner';
import { InactivityModal } from '../components/InactivityModal';
import { OnboardingCard, OnboardingStatus } from '../components/OnboardingCard';
import { EditPatientModal } from '../components/EditPatientModal';

const IANA_TIMEZONES = [
  'Asia/Kolkata',
  'Asia/Dubai',
  'Asia/Singapore',
  'Asia/Tokyo',
  'Asia/Bangkok',
  'Asia/Colombo',
  'Asia/Kathmandu',
  'Asia/Dhaka',
  'Europe/London',
  'Europe/Paris',
  'Europe/Berlin',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'Australia/Sydney',
  'UTC',
];

export const DoctorDashboard: React.FC = () => {
  const { profile, clinic, token } = useAuth();

  const [queueData, setQueueData] = useState<any>(null);
  const [financialReports, setFinancialReports] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [callingNext, setCallingNext] = useState(false);
  const [markingDone, setMarkingDone] = useState(false);
  const [billAmountInput, setBillAmountInput] = useState<string>('500');
  const [actionNotice, setActionNotice] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Active view section: 'consultation', 'reports', 'audit', 'staff', or 'settings'
  const [activeTab, setActiveTab] = useState<'consultation' | 'reports' | 'audit' | 'staff' | 'settings'>('consultation');
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [loadingAudit, setLoadingAudit] = useState(false);

  // Pilot Readiness state: Offline Tracking & Onboarding
  const [lastUpdated, setLastUpdated] = useState<Date | null>(new Date());
  const [onboardingStatus, setOnboardingStatus] = useState<OnboardingStatus | null>(null);

  // Clinic Settings tab state
  const [settingsName, setSettingsName] = useState<string>(clinic?.name || '');
  const [settingsSlug, setSettingsSlug] = useState<string>(clinic?.slug || '');
  const [settingsAddress, setSettingsAddress] = useState<string>(clinic?.address || '');
  const [settingsPhone, setSettingsPhone] = useState<string>(clinic?.phone || '');
  const [settingsTimezone, setSettingsTimezone] = useState<string>(clinic?.timezone || 'Asia/Kolkata');
  const [settingsAvgMins, setSettingsAvgMins] = useState<number>(clinic?.avg_consultation_mins || 10);
  const [settingsIdleMins, setSettingsIdleMins] = useState<number>(clinic?.receptionist_idle_minutes || 120);
  const [savingSettings, setSavingSettings] = useState<boolean>(false);
  const [settingsSuccess, setSettingsSuccess] = useState<string | null>(null);
  const [settingsError, setSettingsError] = useState<string | null>(null);

  // Global Session Revocation
  const [showLogoutAllModal, setShowLogoutAllModal] = useState<boolean>(false);
  const [loggingOutAll, setLoggingOutAll] = useState<boolean>(false);

  // Patient detail correction modal
  const [selectedEditPatient, setSelectedEditPatient] = useState<{
    appointmentId: string;
    name: string;
    phone: string;
  } | null>(null);

  // Staff management state
  const [staffList, setStaffList] = useState<StaffMember[]>([]);
  const [loadingStaff, setLoadingStaff] = useState(false);
  const [staffActionLoading, setStaffActionLoading] = useState<string | null>(null);
  const [deactivateModalStaff, setDeactivateModalStaff] = useState<StaffMember | null>(null);
  const [passwordModalStaff, setPasswordModalStaff] = useState<StaffMember | null>(null);
  const [newStaffPassword, setNewStaffPassword] = useState('');
  const [ownerAuthPassword, setOwnerAuthPassword] = useState('');
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [settingPassword, setSettingPassword] = useState(false);

  const fetchStaff = async () => {
    if (!token) return;
    try {
      setLoadingStaff(true);
      const res = await api.getStaffList(token);
      setStaffList(res || []);
    } catch (err: any) {
      console.error('Failed to fetch staff list:', err);
    } finally {
      setLoadingStaff(false);
    }
  };

  const fetchAuditLogs = async () => {
    if (!token) return;
    try {
      setLoadingAudit(true);
      const res = await api.getAuditLogs(token);
      setAuditLogs(res || []);
    } catch (err) {
      console.error('Failed to fetch audit logs:', err);
    } finally {
      setLoadingAudit(false);
    }
  };

  // Staff creation modal state
  const [showAddModal, setShowAddModal] = useState(false);
  const [creatingStaff, setCreatingStaff] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [phone, setPhone] = useState('');
  const [staffError, setStaffError] = useState<string | null>(null);

  // Bill editing state
  const [editingBillId, setEditingBillId] = useState<string | null>(null);
  const [editBillAmount, setEditBillAmount] = useState<string>('');
  const [savingBillEdit, setSavingBillEdit] = useState(false);

  // Phase 5: UPI Settings Modal state
  const [showUpiModal, setShowUpiModal] = useState(false);
  const [upiId, setUpiId] = useState(clinic?.upi_id || '');
  const [upiPayeeName, setUpiPayeeName] = useState(clinic?.upi_payee_name || '');
  const [upiEnabled, setUpiEnabled] = useState(Boolean(clinic?.upi_enabled));
  const [upiPassword, setUpiPassword] = useState('');
  const [savingUpi, setSavingUpi] = useState(false);
  const [upiError, setUpiError] = useState<string | null>(null);

  // Phase 5: Payment Reversal Modal state
  const [reverseItem, setReverseItem] = useState<any | null>(null);
  const [reverseReason, setReverseReason] = useState('');
  const [reversingPayment, setReversingPayment] = useState(false);

  // Phase 6: Notification Settings Modal state
  const [showNotifModal, setShowNotifModal] = useState(false);
  const [notifySms, setNotifySms] = useState(Boolean(clinic?.notify_sms_enabled));
  const [notifyWhatsapp, setNotifyWhatsapp] = useState(clinic?.notify_whatsapp_enabled !== false);
  const [notifyThreshold, setNotifyThreshold] = useState(clinic?.notify_threshold_ahead || 2);
  const [dailyCap, setDailyCap] = useState(clinic?.daily_notification_cap || 200);
  const [savingNotif, setSavingNotif] = useState(false);
  const [notifError, setNotifError] = useState<string | null>(null);

  // Test Notification state
  const [testPhone, setTestPhone] = useState('');
  const [testChannel, setTestChannel] = useState<'whatsapp' | 'sms'>('whatsapp');
  const [testingNotif, setTestingNotif] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);

  const fetchDashboardData = async (isSilent = false) => {
    if (!token) return;
    try {
      if (!isSilent) setLoading(true);
      const [queueRes, reportsRes, staffRes] = await Promise.all([
        api.getTodayQueue(token),
        api.getFinancialReports(token).catch(() => null),
        api.getStaffList(token).catch(() => []),
      ]);
      setQueueData(queueRes);
      if (reportsRes) setFinancialReports(reportsRes);
      if (staffRes) setStaffList(staffRes);
      setLastUpdated(new Date());
      fetchOnboardingStatus();
    } catch (err: any) {
      console.error('Failed to load doctor dashboard:', err);
      setActionNotice({ type: 'error', message: err.message || 'Failed to fetch queue data.' });
    } finally {
      if (!isSilent) setLoading(false);
    }
  };

  const fetchOnboardingStatus = async () => {
    if (!token) return;
    try {
      const res = await api.getOnboardingStatus(token);
      setOnboardingStatus(res);
    } catch (e) {
      console.warn('Failed to load onboarding status:', e);
    }
  };

  const fetchClinicSettings = async () => {
    if (!token) return;
    try {
      const res = await api.getClinicProfileSettings(token);
      if (res) {
        setSettingsName(res.name || '');
        setSettingsSlug(res.slug || '');
        setSettingsAddress(res.address || '');
        setSettingsPhone(res.phone || '');
        setSettingsTimezone(res.timezone || 'Asia/Kolkata');
        setSettingsAvgMins(res.avg_consultation_mins || 10);
        setSettingsIdleMins(res.receptionist_idle_minutes || 120);
      }
    } catch (err: any) {
      console.error('Failed to load clinic settings:', err);
    }
  };

  const handleSaveClinicSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSavingSettings(true);
    setSettingsError(null);
    setSettingsSuccess(null);
    try {
      await api.updateClinicProfileSettings({
        name: settingsName.trim(),
        address: settingsAddress.trim() || undefined,
        phone: settingsPhone.trim() || undefined,
        timezone: settingsTimezone,
        avg_consultation_mins: Number(settingsAvgMins),
        receptionist_idle_minutes: Number(settingsIdleMins),
      }, token);
      setSettingsSuccess('Clinic profile settings updated successfully.');
      fetchDashboardData(true);
      fetchOnboardingStatus();
    } catch (err: any) {
      setSettingsError(err.message || 'Failed to save clinic settings.');
    } finally {
      setSavingSettings(false);
    }
  };

  const handleLogoutAll = async () => {
    if (!token) return;
    setLoggingOutAll(true);
    try {
      await api.logoutAllSessions(token);
      setShowLogoutAllModal(false);
      window.location.href = '/login?reason=revoked';
    } catch (err: any) {
      alert(err.message || 'Failed to revoke sessions.');
      setLoggingOutAll(false);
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

  // Realtime subscription (Staff JWT authenticated & filtered by clinic_id)
  useEffect(() => {
    if (!clinic?.id || !token) return;

    supabase.realtime.setAuth(token);

    // After lockdown, staff dashboards listen exclusively to queue_status version bumps.
    // The database trigger fn_bump_queue_status_version bumps version on every appointment
    // insert, delete, status transition, payment claim, and payment completion.
    const channel = supabase
      .channel(`doctor-queue-${clinic.id}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'queue_status',
          filter: `clinic_id=eq.${clinic.id}`,
        },
        () => fetchDashboardData(true)
      )
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
    };
  }, [clinic?.id, token]);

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

  const handleMarkDone = async (appointmentId: string) => {
    if (!token) return;
    const amount = parseFloat(billAmountInput);
    if (isNaN(amount) || amount < 0 || amount > 100000) {
      setActionNotice({ type: 'error', message: 'Bill amount must be between ₹0.00 and ₹1,00,000.00.' });
      return;
    }

    setMarkingDone(true);
    setActionNotice(null);
    try {
      const res = await api.markDone(appointmentId, amount, token);
      setActionNotice({ type: 'success', message: res.message });
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to complete consultation.' });
    } finally {
      setMarkingDone(false);
    }
  };

  const handleSaveBillEdit = async (appointmentId: string) => {
    if (!token) return;
    const amount = parseFloat(editBillAmount);
    if (isNaN(amount) || amount < 0 || amount > 100000) {
      setActionNotice({ type: 'error', message: 'Bill amount must be between ₹0.00 and ₹1,00,000.00.' });
      return;
    }

    setSavingBillEdit(true);
    try {
      await api.updateBillAmount(appointmentId, amount, token);
      setActionNotice({ type: 'success', message: `Bill amount updated to ₹${amount.toFixed(2)}.` });
      setEditingBillId(null);
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to update bill amount.' });
    } finally {
      setSavingBillEdit(false);
    }
  };

  // Phase 5: UPI Settings submit handler
  const handleSaveUpiSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setUpiError(null);
    setSavingUpi(true);

    try {
      await api.updateUpiSettings({
        upi_id: upiId.trim(),
        upi_payee_name: upiPayeeName.trim(),
        upi_enabled: upiEnabled,
        password: upiPassword,
      }, token);

      setActionNotice({ type: 'success', message: 'Clinic UPI payment settings updated successfully!' });
      setShowUpiModal(false);
      setUpiPassword('');
      await fetchDashboardData(true);
    } catch (err: any) {
      setUpiError(err.message || 'Failed to update UPI settings.');
    } finally {
      setSavingUpi(false);
    }
  };

  // Phase 5: Reverse Payment handler
  const handleConfirmReverse = async () => {
    if (!token || !reverseItem || !reverseReason.trim()) return;
    if (reverseReason.trim().length < 5) {
      setActionNotice({ type: 'error', message: 'Reversal reason must be at least 5 characters.' });
      return;
    }

    setReversingPayment(true);
    try {
      const res = await api.reversePayment(reverseItem.id, reverseReason.trim(), token);
      setActionNotice({ type: 'success', message: res.message });
      setReverseItem(null);
      setReverseReason('');
      await fetchDashboardData(true);
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to reverse payment.' });
    } finally {
      setReversingPayment(false);
    }
  };

  const handleAddStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setStaffError(null);
    setCreatingStaff(true);

    try {
      await api.createStaff({
        full_name: fullName,
        email,
        password,
        phone: phone || undefined,
        role: 'receptionist',
      }, token);

      setFullName('');
      setEmail('');
      setPassword('');
      setPhone('');
      setShowAddModal(false);
      setActionNotice({ type: 'success', message: 'Receptionist account created successfully!' });
      await fetchDashboardData(true);
      await fetchStaff();
    } catch (err: any) {
      setStaffError(err.message || 'Failed to create receptionist account.');
    } finally {
      setCreatingStaff(false);
    }
  };

  const handleToggleStaffStatus = async (staff: StaffMember) => {
    if (!token) return;
    setStaffActionLoading(staff.id);
    try {
      const nextState = !staff.is_active;
      const res = await api.updateStaffStatus(staff.id, nextState, token);
      setActionNotice({ type: 'success', message: res.message });
      setDeactivateModalStaff(null);
      await fetchStaff();
    } catch (err: any) {
      setActionNotice({ type: 'error', message: err.message || 'Failed to update staff status.' });
    } finally {
      setStaffActionLoading(null);
    }
  };

  const handleSetStaffPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !passwordModalStaff) return;
    if (newStaffPassword.length < 10) {
      setPasswordError('New password must be at least 10 characters.');
      return;
    }
    if (!ownerAuthPassword) {
      setPasswordError('Please re-enter your owner password to authorize this change.');
      return;
    }
    setSettingPassword(true);
    setPasswordError(null);
    try {
      const res = await api.setStaffPassword(passwordModalStaff.id, newStaffPassword, ownerAuthPassword, token);
      setActionNotice({ type: 'success', message: res.message });
      setPasswordModalStaff(null);
      setNewStaffPassword('');
      setOwnerAuthPassword('');
    } catch (err: any) {
      setPasswordError(err.message || 'Failed to set new password.');
    } finally {
      setSettingPassword(false);
    }
  };

  const handleSaveNotificationSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSavingNotif(true);
    setNotifError(null);
    try {
      await api.updateNotificationSettings({
        notify_sms_enabled: notifySms,
        notify_whatsapp_enabled: notifyWhatsapp,
        notify_threshold_ahead: Number(notifyThreshold),
        daily_notification_cap: Number(dailyCap),
      }, token);
      setActionNotice({ type: 'success', message: 'Notification preferences saved successfully!' });
      setShowNotifModal(false);
      await fetchDashboardData(true);
    } catch (err: any) {
      setNotifError(err.message || 'Failed to update notification settings.');
    } finally {
      setSavingNotif(false);
    }
  };

  const handleSendTestNotification = async () => {
    if (!token || !testPhone.trim()) {
      setTestResult('Please enter a valid mobile number.');
      return;
    }
    setTestingNotif(true);
    setTestResult(null);
    try {
      const res = await api.sendTestNotification(testPhone.trim(), testChannel, token);
      setTestResult(`Success: ${res.message}`);
    } catch (err: any) {
      setTestResult(`Failed: ${err.message || 'Delivery error'}`);
    } finally {
      setTestingNotif(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <OfflineBanner lastUpdated={lastUpdated} onReconnect={() => fetchDashboardData(true)} />
      <InactivityModal />

      {/* Onboarding Checklist Card */}
      {onboardingStatus && (
        <OnboardingCard
          status={onboardingStatus}
          slug={clinic?.slug || ''}
          token={token || ''}
          onRefresh={fetchOnboardingStatus}
          onOpenSettingsTab={() => {
            setActiveTab('settings');
            fetchClinicSettings();
          }}
          onOpenStaffTab={() => {
            setActiveTab('staff');
            fetchStaff();
          }}
          onOpenUpiTab={() => {
            setActiveTab('settings');
            fetchClinicSettings();
          }}
        />
      )}
      
      {/* Doctor Welcome Banner */}
      <div className="bg-gradient-to-r from-teal-900 via-teal-800 to-slate-900 rounded-3xl p-6 sm:p-8 text-white shadow-lg relative overflow-hidden flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="relative z-10">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-800/80 text-teal-300 text-xs font-semibold mb-3 border border-teal-700">
            <ShieldCheck className="w-3.5 h-3.5" />
            Doctor Portal &bull; Owner Access
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
            Welcome, {profile?.full_name || 'Doctor'}
          </h1>
          <p className="mt-1 text-sm text-teal-200 flex items-center gap-2 flex-wrap">
            <Building2 className="w-4 h-4 text-teal-400" />
            <span className="font-semibold text-white">{clinic?.name}</span>
            <span className="text-teal-400">&bull;</span>
            <span>Slug: <code className="bg-teal-950/60 px-2 py-0.5 rounded text-teal-300 font-mono text-xs">{clinic?.slug}</code></span>
            <span className="text-teal-400">&bull;</span>
            <span>Timezone: {clinic?.timezone}</span>
          </p>
        </div>

        <div className="relative z-10 flex items-center gap-2.5 shrink-0 flex-wrap">
          {/* Phase 6 Notification Settings Button */}
          <button
            onClick={() => {
              setNotifySms(Boolean(clinic?.notify_sms_enabled));
              setNotifyWhatsapp(clinic?.notify_whatsapp_enabled !== false);
              setNotifyThreshold(clinic?.notify_threshold_ahead || 2);
              setDailyCap(clinic?.daily_notification_cap || 200);
              setNotifError(null);
              setTestResult(null);
              setShowNotifModal(true);
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-2xl bg-teal-800 hover:bg-teal-700 text-white font-bold text-xs border border-teal-600/70 shadow-md transition"
          >
            <Bell className="w-4 h-4 text-teal-300" />
            <span>Alerts & SMS</span>
          </button>

          {/* Phase 5 UPI Settings Button */}
          <button
            onClick={() => {
              setUpiId(clinic?.upi_id || '');
              setUpiPayeeName(clinic?.upi_payee_name || clinic?.name || '');
              setUpiEnabled(Boolean(clinic?.upi_enabled));
              setUpiPassword('');
              setUpiError(null);
              setShowUpiModal(true);
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-2xl bg-teal-800 hover:bg-teal-700 text-white font-bold text-xs border border-teal-600/70 shadow-md transition"
          >
            <Smartphone className="w-4 h-4 text-teal-300" />
            <span>UPI Settings</span>
          </button>

          {/* Add Staff Button */}
          <button
            onClick={() => {
              setStaffError(null);
              setShowAddModal(true);
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-2xl bg-teal-800 hover:bg-teal-700 text-white font-bold text-xs border border-teal-600/70 shadow-md transition"
          >
            <UserPlus className="w-4 h-4 text-teal-300" />
            <span>Add Staff</span>
          </button>

          <Link
            to="/doctor/qr"
            onClick={() => {
              if (token) api.markOnboardingStep('qr_poster', token).then(fetchOnboardingStatus).catch(() => {});
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-2xl bg-teal-500 hover:bg-teal-400 text-teal-950 font-bold text-xs shadow-md transition"
          >
            <QrCode className="w-4 h-4" />
            <span>QR Poster</span>
          </Link>

          {clinic?.slug && (
            <a
              href={`/queue/${clinic.slug}`}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => {
                if (token) api.markOnboardingStep('tv_display', token).then(fetchOnboardingStatus).catch(() => {});
              }}
              className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-2xl bg-teal-850 bg-teal-900/80 hover:bg-teal-700/80 text-white font-bold text-xs border border-teal-600/60 shadow-md transition"
              title="Open Live Waiting Room TV Display"
            >
              <Tv className="w-4 h-4 text-teal-400" />
              <span>TV Display</span>
            </a>
          )}
        </div>
      </div>

      {/* Read-Only Mode Banner */}
      {clinic?.read_only && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-amber-600 shrink-0" />
          <div>
            <span className="font-bold block">Clinic Subscription Expired (Read-Only Mode)</span>
            <span>Your trial or subscription period has ended. Queue modifications and new consultations are disabled.</span>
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
            className="text-slate-400 hover:text-slate-600 font-bold px-1"
          >
            &times;
          </button>
        </div>
      )}

      {/* Tab Navigation */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-2 overflow-x-auto scrollbar-none max-w-full">
        <button
          onClick={() => setActiveTab('consultation')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 shrink-0 whitespace-nowrap ${
            activeTab === 'consultation'
              ? 'bg-teal-600 text-white shadow-sm'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <Activity className="w-4 h-4" />
          <span>Consultation Lounge & Queue</span>
        </button>

        <button
          onClick={() => setActiveTab('reports')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 shrink-0 whitespace-nowrap ${
            activeTab === 'reports'
              ? 'bg-teal-600 text-white shadow-sm'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <TrendingUp className="w-4 h-4" />
          <span>Financial Reports & Accounting</span>
        </button>

        <button
          onClick={() => {
            setActiveTab('audit');
            fetchAuditLogs();
          }}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 shrink-0 whitespace-nowrap ${
            activeTab === 'audit'
              ? 'bg-teal-600 text-white shadow-sm'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <ShieldCheck className="w-4 h-4" />
          <span>Security Audit Trail</span>
        </button>

        <button
          onClick={() => {
            setActiveTab('staff');
            fetchStaff();
          }}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 shrink-0 whitespace-nowrap ${
            activeTab === 'staff'
              ? 'bg-teal-600 text-white shadow-sm'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <Users className="w-4 h-4" />
          <span>Staff & Access ({staffList.length})</span>
        </button>

        <button
          onClick={() => {
            setActiveTab('settings');
            fetchClinicSettings();
          }}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 shrink-0 whitespace-nowrap ${
            activeTab === 'settings'
              ? 'bg-teal-600 text-white shadow-sm'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <Settings className="w-4 h-4" />
          <span>Clinic Settings</span>
        </button>
      </div>

      {/* VIEW 1: CONSULTATION ROOM & QUEUE */}
      {activeTab === 'consultation' && (
        <>
          {/* Today's Operational Metrics */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Earnings Today</span>
                <div className="text-2xl font-black text-slate-900 mt-1">
                  ₹{(queueData?.stats?.total_earnings ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </div>
                <span className="text-[11px] text-teal-600 font-medium">Billed consultations</span>
              </div>
              <div className="w-12 h-12 rounded-xl bg-teal-50 text-teal-600 flex items-center justify-center">
                <IndianRupee className="w-6 h-6" />
              </div>
            </div>

            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Patients Seen</span>
                <div className="text-2xl font-black text-emerald-600 mt-1">
                  {queueData?.stats?.done_count ?? 0}
                </div>
                <span className="text-[11px] text-slate-400">Completed visits</span>
              </div>
              <div className="w-12 h-12 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center">
                <CheckCircle2 className="w-6 h-6" />
              </div>
            </div>

            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Waiting for Doctor</span>
                <div className="text-2xl font-black text-blue-600 mt-1">
                  {queueData?.stats?.waiting_count ?? 0}
                </div>
                <span className="text-[11px] text-slate-400">In queue lounge</span>
              </div>
              <div className="w-12 h-12 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center">
                <Users className="w-6 h-6" />
              </div>
            </div>

            <div className="bg-white p-5 rounded-2xl border border-slate-200/90 shadow-sm flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">Pending Bookings</span>
                <div className="text-2xl font-black text-amber-600 mt-1">
                  {queueData?.stats?.pending_count ?? 0}
                </div>
                <span className="text-[11px] text-slate-400">At reception desk</span>
              </div>
              <div className="w-12 h-12 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center">
                <Clock className="w-6 h-6" />
              </div>
            </div>
          </div>

          {/* Consultation Room on Left, Waiting Queue on Right */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Consultation Room (6 cols) */}
            <div className="lg:col-span-6 bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-6">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                <div>
                  <span className="text-[11px] font-bold text-teal-600 uppercase tracking-wider">Consultation Room</span>
                  <h2 className="text-lg font-black text-slate-900 mt-0.5">Current Patient</h2>
                </div>
                <button
                  onClick={handleCallNext}
                  disabled={callingNext}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50"
                  title="Call lowest waiting token into consultation"
                >
                  {callingNext ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <PhoneCall className="w-3.5 h-3.5" />}
                  <span>Call Next</span>
                </button>
              </div>

              {queueData?.in_consultation ? (
                <div className="space-y-5">
                  <div className="p-5 rounded-2xl bg-teal-50/70 border border-teal-200 flex items-start justify-between gap-4">
                    <div className="flex items-start gap-3.5">
                      <div className="w-14 h-14 rounded-2xl bg-teal-600 text-white flex flex-col items-center justify-center shrink-0 shadow-md">
                        <span className="text-[10px] font-bold uppercase">Token</span>
                        <span className="text-xl font-black leading-none">#{queueData.in_consultation.token_number}</span>
                      </div>
                      <div>
                        <span className="px-2.5 py-0.5 rounded-full bg-teal-100 text-teal-800 text-[10px] font-bold uppercase">
                          In Consultation Now
                        </span>
                        <h3 className="text-base font-bold text-slate-900 mt-1">{queueData.in_consultation.patient_name}</h3>
                        <p className="text-xs text-slate-500 font-mono">{queueData.in_consultation.masked_phone}</p>
                      </div>
                    </div>
                  </div>

                  {queueData.in_consultation.reason && (
                    <div className="p-4 rounded-2xl bg-slate-50 border border-slate-100">
                      <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                        Reason for Visit / Symptoms
                      </span>
                      <p className="text-xs text-slate-700 leading-relaxed font-medium">
                        {queueData.in_consultation.reason}
                      </p>
                    </div>
                  )}

                  {/* Mark Done & Consultation Bill Form */}
                  <div className="p-5 rounded-2xl bg-slate-50 border border-slate-200/80 space-y-3">
                    <label className="text-xs font-bold text-slate-700 block">
                      Consultation Fee (₹) *
                    </label>
                    <div className="flex items-center gap-3">
                      <div className="relative flex-1">
                        <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 font-bold text-sm">₹</span>
                        <input
                          type="number"
                          step="1"
                          min="0"
                          max="100000"
                          required
                          value={billAmountInput}
                          onChange={(e) => setBillAmountInput(e.target.value)}
                          className="w-full pl-8 pr-3.5 py-2.5 rounded-xl border border-slate-200 text-sm font-bold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none"
                        />
                      </div>
                      <button
                        onClick={() => handleMarkDone(queueData.in_consultation.id)}
                        disabled={markingDone}
                        className="py-2.5 px-6 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-md shadow-emerald-600/20 transition disabled:opacity-50 flex items-center gap-1.5"
                      >
                        {markingDone ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                        <span>Mark Done & Bill</span>
                      </button>
                    </div>
                    <p className="text-[11px] text-slate-400">
                      Enter 0 for free consultations. The patient will be directed to settle at reception.
                    </p>
                  </div>
                </div>
              ) : (
                <div className="py-16 text-center text-slate-400 text-xs">
                  <UserCheck className="w-12 h-12 text-slate-200 mx-auto mb-3" />
                  <p className="font-semibold text-slate-600 text-sm">No patient currently in consultation</p>
                  <p className="text-[11px] mt-1">Click "Call Next" to invite the next waiting patient.</p>
                </div>
              )}
            </div>

            {/* Waiting Queue & Completed Visits (6 cols) */}
            <div className="lg:col-span-6 space-y-6">
              {/* Waiting Lounge Queue */}
              <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
                <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                  <div>
                    <h2 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                      <Users className="w-4 h-4 text-teal-600" />
                      Waiting Patients
                    </h2>
                    <p className="text-[11px] text-slate-400">Ready in clinic lounge</p>
                  </div>
                  <span className="px-2.5 py-1 rounded-full bg-blue-100 text-blue-800 text-xs font-bold">
                    {queueData?.waiting?.length || 0} waiting
                  </span>
                </div>

                {queueData?.waiting?.length === 0 ? (
                  <div className="py-8 text-center text-slate-400 text-xs">
                    <p className="font-semibold text-slate-600">No patients waiting in lounge</p>
                  </div>
                ) : (
                  <div className="space-y-2.5 max-h-[300px] overflow-y-auto pr-1">
                    {queueData?.waiting?.map((item: any, idx: number) => (
                      <div 
                        key={item.id} 
                        className="p-3.5 rounded-2xl border border-slate-200/80 bg-white flex items-center justify-between"
                      >
                        <div className="flex items-center gap-3">
                          <div className="w-9 h-9 rounded-xl bg-slate-100 text-slate-700 flex flex-col items-center justify-center font-mono">
                            <span className="text-xs font-black">#{item.token_number}</span>
                          </div>
                          <div>
                            <h4 className="text-xs font-bold text-slate-800">{item.patient_name}</h4>
                            <p className="text-[11px] text-slate-400 truncate max-w-[200px]">{item.reason || 'General checkup'}</p>
                          </div>
                        </div>
                        {idx === 0 && (
                          <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 text-[10px] font-bold">
                            Next
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Completed Consultations & Reversal Action */}
              <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
                <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                  <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    Completed Today ({queueData?.done?.length || 0})
                  </h3>
                  <span className="text-xs text-slate-400">Doctor edits amount or reverses payment</span>
                </div>

                {queueData?.done?.length === 0 ? (
                  <p className="text-xs text-slate-400 text-center py-4">No completed consultations yet today.</p>
                ) : (
                  <div className="space-y-2.5 max-h-[300px] overflow-y-auto pr-1">
                    {queueData?.done?.map((item: any) => (
                      <div key={item.id} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/50 flex items-center justify-between gap-3 text-xs">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-bold text-slate-700">#{item.token_number}</span>
                            <span className="font-semibold text-slate-800">{item.patient_name}</span>
                            {item.status === 'Paid' ? (
                              <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold">
                                Paid
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[10px] font-bold">
                                Unpaid
                              </span>
                            )}
                          </div>
                          <span className="text-[11px] text-slate-500 font-mono">
                            Bill: ₹{Number(item.bill_amount).toFixed(2)}
                          </span>
                        </div>

                        {/* Bill Editing / Reversal Buttons */}
                        <div className="flex items-center gap-2">
                          {editingBillId === item.id ? (
                            <div className="flex items-center gap-1.5">
                              <input
                                type="number"
                                min="0"
                                max="100000"
                                value={editBillAmount}
                                onChange={(e) => setEditBillAmount(e.target.value)}
                                className="w-20 px-2 py-1 rounded border text-xs font-mono font-bold"
                              />
                              <button
                                onClick={() => handleSaveBillEdit(item.id)}
                                disabled={savingBillEdit}
                                className="px-2 py-1 rounded bg-teal-600 hover:bg-teal-700 text-white font-bold text-[10px] disabled:opacity-50 flex items-center gap-1"
                              >
                                {savingBillEdit ? <Loader2 className="w-3 h-3 animate-spin" /> : 'Save'}
                              </button>
                              <button
                                onClick={() => setEditingBillId(null)}
                                className="px-1.5 py-1 text-slate-400 text-[10px]"
                              >
                                Cancel
                              </button>
                            </div>
                          ) : item.status !== 'Paid' ? (
                            <button
                              onClick={() => {
                                setEditingBillId(item.id);
                                setEditBillAmount(item.bill_amount.toString());
                              }}
                              className="px-2.5 py-1 rounded-lg border border-slate-200 text-[11px] font-semibold text-slate-600 hover:bg-white transition flex items-center gap-1"
                            >
                              <Edit3 className="w-3 h-3 text-slate-400" />
                              <span>Edit Bill</span>
                            </button>
                          ) : (
                            <button
                              onClick={() => {
                                setReverseItem(item);
                                setReverseReason('');
                              }}
                              className="px-2.5 py-1 rounded-lg border border-red-200 bg-red-50/50 text-[11px] font-semibold text-red-600 hover:bg-red-100 transition flex items-center gap-1"
                              title="Reverse Mistaken Payment"
                            >
                              <RotateCcw className="w-3 h-3 text-red-500" />
                              <span>Reverse</span>
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}

      {/* VIEW 2: FINANCIAL REPORTS & ACCOUNTING (PHASE 5) */}
      {activeTab === 'reports' && financialReports && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {/* Today's Breakdown */}
            <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-xs font-bold text-teal-600 uppercase tracking-wider">Today</span>
                <span className="text-xs text-slate-400">{financialReports.today.paid_count} settled</span>
              </div>
              <div>
                <span className="text-xs text-slate-400 block">Total Revenue</span>
                <span className="text-3xl font-black text-slate-900 mt-1 block">
                  ₹{financialReports.today.total_revenue.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-100 text-xs">
                <div>
                  <span className="text-slate-400 block">Cash</span>
                  <span className="font-bold text-slate-800">₹{financialReports.today.cash_revenue.toFixed(2)}</span>
                </div>
                <div>
                  <span className="text-slate-400 block">UPI Direct</span>
                  <span className="font-bold text-teal-700">₹{financialReports.today.upi_revenue.toFixed(2)}</span>
                </div>
              </div>
            </div>

            {/* This Week's Breakdown */}
            <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-xs font-bold text-teal-600 uppercase tracking-wider">This Week (Mon–Sun)</span>
                <span className="text-xs text-slate-400">{financialReports.this_week.paid_count} settled</span>
              </div>
              <div>
                <span className="text-xs text-slate-400 block">Total Revenue</span>
                <span className="text-3xl font-black text-slate-900 mt-1 block">
                  ₹{financialReports.this_week.total_revenue.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-100 text-xs">
                <div>
                  <span className="text-slate-400 block">Cash</span>
                  <span className="font-bold text-slate-800">₹{financialReports.this_week.cash_revenue.toFixed(2)}</span>
                </div>
                <div>
                  <span className="text-slate-400 block">UPI Direct</span>
                  <span className="font-bold text-teal-700">₹{financialReports.this_week.upi_revenue.toFixed(2)}</span>
                </div>
              </div>
            </div>

            {/* This Month's Breakdown */}
            <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-xs font-bold text-teal-600 uppercase tracking-wider">This Month</span>
                <span className="text-xs text-slate-400">{financialReports.this_month.paid_count} settled</span>
              </div>
              <div>
                <span className="text-xs text-slate-400 block">Total Revenue</span>
                <span className="text-3xl font-black text-slate-900 mt-1 block">
                  ₹{financialReports.this_month.total_revenue.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-100 text-xs">
                <div>
                  <span className="text-slate-400 block">Cash</span>
                  <span className="font-bold text-slate-800">₹{financialReports.this_month.cash_revenue.toFixed(2)}</span>
                </div>
                <div>
                  <span className="text-slate-400 block">UPI Direct</span>
                  <span className="font-bold text-teal-700">₹{financialReports.this_month.upi_revenue.toFixed(2)}</span>
                </div>
              </div>
            </div>
          </div>

          {/* Unpaid Bills List */}
          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                  <Receipt className="w-5 h-5 text-amber-600" />
                  Unpaid Consultation Bills ({financialReports.unpaid_bills.length})
                </h3>
                <p className="text-[11px] text-slate-400">All uncollected bills across all clinic dates</p>
              </div>
            </div>

            {financialReports.unpaid_bills.length === 0 ? (
              <p className="text-xs text-slate-400 text-center py-8">Zero unpaid bills! All completed visits are settled.</p>
            ) : (
              <div className="space-y-3">
                {financialReports.unpaid_bills.map((bill: any) => (
                  <div 
                    key={bill.id} 
                    className={`p-4 rounded-2xl border flex items-center justify-between gap-4 text-xs ${
                      bill.is_older_day ? 'bg-amber-50/50 border-amber-300' : 'bg-slate-50 border-slate-200'
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-bold text-slate-800">#{bill.token_number || '—'}</span>
                        <span className="font-bold text-slate-900">{bill.patient_name}</span>
                        {bill.is_older_day && (
                          <span className="px-2 py-0.5 rounded-full bg-red-100 text-red-800 text-[10px] font-bold">
                            {bill.unpaid_since_text}
                          </span>
                        )}
                      </div>
                      <p className="text-slate-400 text-[11px] mt-0.5">Date: {bill.appointment_date}</p>
                    </div>
                    <span className="text-base font-black text-slate-900">₹{bill.bill_amount.toFixed(2)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* VIEW 5: CLINIC SETTINGS (OWNER ONLY) */}
      {activeTab === 'settings' && (
        <div className="space-y-6">
          {/* Header Card */}
          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 sm:p-7">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <div className="p-2.5 rounded-2xl bg-teal-50 border border-teal-200/80 text-teal-700">
                    <Settings className="w-5 h-5" />
                  </div>
                  <div>
                    <h2 className="text-lg font-black text-slate-900 tracking-tight">
                      Clinic Settings & Configuration
                    </h2>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Configure your clinic profile, operating timezone, consultation estimates, and session policies.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {settingsSuccess && (
            <div className="p-4 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>{settingsSuccess}</span>
            </div>
          )}

          {settingsError && (
            <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
              <span>{settingsError}</span>
            </div>
          )}

          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 sm:p-8">
            <form onSubmit={handleSaveClinicSettings} className="space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {/* Clinic Name */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Name *
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={100}
                    value={settingsName}
                    onChange={(e) => setSettingsName(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  />
                  <p className="text-[11px] text-slate-400 mt-1">Appears on patient status links, slips, and posters.</p>
                </div>

                {/* Read-Only Slug */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider flex items-center gap-1.5">
                    <span>Clinic URL Slug</span>
                    <Lock className="w-3.5 h-3.5 text-amber-600" />
                  </label>
                  <div className="relative">
                    <input
                      type="text"
                      readOnly
                      disabled
                      value={settingsSlug}
                      className="w-full px-4 py-2.5 rounded-xl border border-slate-200 bg-slate-100 text-xs font-mono font-bold text-slate-500 cursor-not-allowed select-all"
                    />
                    <span className="absolute right-3 top-2.5 text-[10px] font-bold text-amber-700 bg-amber-100 px-2 py-0.5 rounded-full">
                      Locked (QR Protected)
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">
                    Slug cannot be changed to prevent breaking previously printed QR posters and cards.
                  </p>
                </div>

                {/* Contact Phone */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Phone Number
                  </label>
                  <input
                    type="tel"
                    placeholder="e.g. +91 99999 00001"
                    value={settingsPhone}
                    onChange={(e) => setSettingsPhone(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  />
                  <p className="text-[11px] text-slate-400 mt-1">Shown to patients for front desk assistance.</p>
                </div>

                {/* Clinic Physical Address */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Physical Address
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. 101 Medical Enclave, Opp. Civil Hospital"
                    value={settingsAddress}
                    onChange={(e) => setSettingsAddress(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  />
                  <p className="text-[11px] text-slate-400 mt-1">Required to complete pilot readiness onboarding.</p>
                </div>

                {/* Operating Timezone */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Timezone *
                  </label>
                  <select
                    value={settingsTimezone}
                    onChange={(e) => setSettingsTimezone(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  >
                    {IANA_TIMEZONES.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </select>
                  <p className="text-[11px] text-amber-700 font-medium mt-1">
                    ⚠️ Changing timezone is blocked while active appointments exist today.
                  </p>
                </div>

                {/* Average Consultation Minutes */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Average Consultation Duration (1–120 Mins) *
                  </label>
                  <div className="flex items-center gap-3">
                    <input
                      type="number"
                      required
                      min={1}
                      max={120}
                      value={settingsAvgMins}
                      onChange={(e) => setSettingsAvgMins(Number(e.target.value))}
                      disabled={savingSettings}
                      className="w-28 px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                    />
                    <span className="text-xs text-slate-500">minutes per patient</span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">
                    Used to calculate estimated patient wait times when less than 3 consultations have completed today.
                  </p>
                </div>

                {/* Receptionist Idle Inactivity Minutes */}
                <div className="md:col-span-2">
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Receptionist Inactivity Auto-Logout Timeout (15–480 Mins) *
                  </label>
                  <div className="flex items-center gap-3">
                    <input
                      type="number"
                      required
                      min={15}
                      max={480}
                      value={settingsIdleMins}
                      onChange={(e) => setSettingsIdleMins(Number(e.target.value))}
                      disabled={savingSettings}
                      className="w-28 px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                    />
                    <span className="text-xs text-slate-500">minutes of inactivity before auto-logout (default 120)</span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">
                    Protects patient privacy at shared front desk computers. The doctor portal session timeout remains fixed at 60 minutes.
                  </p>
                </div>
              </div>

              <div className="pt-4 border-t border-slate-100 flex items-center justify-end gap-3">
                <button
                  type="submit"
                  disabled={savingSettings}
                  className="px-6 py-3 rounded-xl bg-teal-600 hover:bg-teal-700 active:bg-teal-800 text-white font-bold text-xs shadow-md transition disabled:opacity-50 flex items-center gap-2 min-h-[44px]"
                >
                  {savingSettings ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
                  <span>Save Clinic Settings</span>
                </button>
              </div>
            </form>
          </div>

          {/* Session Security Card */}
          <div className="bg-white rounded-3xl border border-rose-200 shadow-sm p-6 sm:p-7">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h3 className="text-sm font-extrabold text-rose-950 flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-rose-600" />
                  Global Session Security & Revocation
                </h3>
                <p className="text-xs text-slate-500 mt-1 leading-relaxed">
                  Lost a device or suspect compromised credentials? Invalidate all active browser sessions and refresh tokens immediately.
                </p>
              </div>

              <button
                onClick={() => setShowLogoutAllModal(true)}
                className="px-4 py-2.5 rounded-xl border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-xs transition shrink-0 min-h-[44px]"
              >
                Log Out All Devices
              </button>
            </div>
          </div>
        </div>
      )}

      {/* VIEW 3: AUDIT LOG VIEWER */}
      {activeTab === 'audit' && (
        <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <div>
              <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-teal-600" />
                Clinic Audit Trail & Security Timeline
              </h3>
              <p className="text-[11px] text-slate-400">Immutable log of staff actions, logins, status changes, and billing operations</p>
            </div>
            <button
              onClick={fetchAuditLogs}
              className="px-3.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold transition flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>
          </div>

          {loadingAudit ? (
            <div className="py-12 text-center text-xs text-slate-400 flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
              <span>Loading audit logs...</span>
            </div>
          ) : auditLogs.length === 0 ? (
            <p className="text-xs text-slate-400 text-center py-8">No audit events recorded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-400 uppercase text-[10px] tracking-wider">
                    <th className="pb-3 font-semibold">Timestamp</th>
                    <th className="pb-3 font-semibold">Action</th>
                    <th className="pb-3 font-semibold">Role</th>
                    <th className="pb-3 font-semibold">IP Address</th>
                    <th className="pb-3 font-semibold">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditLogs.map((log: any) => (
                    <tr key={log.id} className="hover:bg-slate-50/70 transition">
                      <td className="py-3 text-slate-500 whitespace-nowrap">
                        {new Date(log.created_at).toLocaleString()}
                      </td>
                      <td className="py-3 font-mono font-bold text-slate-900">
                        {log.action}
                      </td>
                      <td className="py-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          log.actor_role === 'owner' ? 'bg-teal-100 text-teal-800' : 'bg-slate-100 text-slate-700'
                        }`}>
                          {log.actor_role || 'system'}
                        </span>
                      </td>
                      <td className="py-3 text-slate-400 font-mono text-[11px]">
                        {log.ip_address || '—'}
                      </td>
                      <td className="py-3 text-slate-600 max-w-xs truncate" title={JSON.stringify(log.details)}>
                        {JSON.stringify(log.details)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* VIEW 4: CLINIC STAFF & TEAM MANAGEMENT */}
      {activeTab === 'staff' && (
        <div className="space-y-6">
          {/* Header Card */}
          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 sm:p-7">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <div className="p-2.5 rounded-2xl bg-teal-50 border border-teal-200/80 text-teal-700">
                    <Users className="w-5 h-5" />
                  </div>
                  <div>
                    <h2 className="text-lg font-black text-slate-900 tracking-tight">Clinic Staff & Receptionist Access</h2>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Manage staff accounts, control live dashboard access, and update credentials
                    </p>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <span className="px-3 py-1.5 rounded-xl bg-slate-100 text-slate-700 text-xs font-bold border border-slate-200">
                  Total Staff: <strong className="text-slate-900">{staffList.length}</strong>
                </span>
                <button
                  onClick={() => {
                    setStaffError(null);
                    setShowAddModal(true);
                  }}
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-md shadow-teal-600/20 transition"
                >
                  <UserPlus className="w-4 h-4" />
                  <span>Add Staff Member</span>
                </button>
              </div>
            </div>
          </div>

          {/* Staff Members List */}
          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 sm:p-7 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
                <span>Active & Inactive Team Members</span>
              </h3>
              <span className="text-xs text-slate-400 font-medium">
                {staffList.filter(s => s.is_active).length} Active &bull; {staffList.filter(s => !s.is_active).length} Inactive
              </span>
            </div>

            {loadingStaff ? (
              <div className="py-16 text-center text-slate-400 text-xs flex flex-col items-center justify-center gap-2">
                <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
                <span>Loading clinic staff members...</span>
              </div>
            ) : staffList.length === 0 ? (
              <div className="py-16 text-center text-slate-400 text-xs">
                <Users className="w-10 h-10 text-slate-200 mx-auto mb-3" />
                <p className="font-bold text-slate-700 text-sm">No staff members found</p>
                <p className="text-xs text-slate-400 mt-1 max-w-sm mx-auto">
                  Click "Add Staff Member" above to create a receptionist account for check-in and queue management.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {staffList.map((member) => {
                  const isOwner = member.role === 'owner';
                  return (
                    <div
                      key={member.id}
                      className="py-4 first:pt-0 last:pb-0 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                    >
                      {/* Left: Info */}
                      <div className="space-y-1">
                        <div className="flex items-center gap-2.5 flex-wrap">
                          <h4 className="text-sm font-extrabold text-slate-900">
                            {member.full_name}
                          </h4>
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider ${
                            isOwner 
                              ? 'bg-purple-100 text-purple-800 border border-purple-200' 
                              : 'bg-teal-100 text-teal-800 border border-teal-200'
                          }`}>
                            {isOwner ? 'Doctor (Owner)' : 'Receptionist'}
                          </span>
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            member.is_active 
                              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' 
                              : 'bg-rose-50 text-rose-700 border border-rose-200'
                          }`}>
                            {member.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </div>

                        <div className="flex items-center gap-4 text-xs text-slate-500 flex-wrap">
                          {member.email && (
                            <span className="flex items-center gap-1.5 font-mono text-[11px] text-slate-600">
                              <Mail className="w-3.5 h-3.5 text-slate-400" />
                              <span>{member.email}</span>
                            </span>
                          )}
                          {member.phone && (
                            <span className="flex items-center gap-1.5 font-mono text-[11px] text-slate-500">
                              <Phone className="w-3.5 h-3.5 text-slate-400" />
                              <span>{member.phone}</span>
                            </span>
                          )}
                          <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
                            <Calendar className="w-3.5 h-3.5" />
                            <span>Added: {new Date(member.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: clinic?.timezone || 'Asia/Kolkata' })}</span>
                          </span>
                        </div>
                      </div>

                      {/* Right: Actions */}
                      <div className="flex items-center gap-2 self-start sm:self-center shrink-0">
                        {isOwner ? (
                          <span className="text-xs text-slate-400 font-semibold px-3 py-1.5 bg-slate-50 rounded-xl border border-slate-100">
                            Owner Account
                          </span>
                        ) : (
                          <>
                            {/* Deactivate / Reactivate button */}
                            <button
                              onClick={() => {
                                if (member.is_active) {
                                  setDeactivateModalStaff(member);
                                } else {
                                  handleToggleStaffStatus(member);
                                }
                              }}
                              disabled={staffActionLoading === member.id}
                              className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition flex items-center gap-1.5 disabled:opacity-50 ${
                                member.is_active
                                  ? 'bg-white hover:bg-rose-50 text-rose-600 border-rose-200'
                                  : 'bg-emerald-600 hover:bg-emerald-700 text-white border-transparent shadow-sm'
                              }`}
                            >
                              {staffActionLoading === member.id ? (
                                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                              ) : member.is_active ? (
                                <UserX className="w-3.5 h-3.5" />
                              ) : (
                                <UserCheck className="w-3.5 h-3.5" />
                              )}
                              <span>{member.is_active ? 'Deactivate' : 'Reactivate'}</span>
                            </button>

                            {/* Set Password button */}
                            <button
                              onClick={() => {
                                setPasswordModalStaff(member);
                                setNewStaffPassword('');
                                setOwnerAuthPassword('');
                                setPasswordError(null);
                              }}
                              className="px-3 py-1.5 rounded-xl text-xs font-bold bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 transition flex items-center gap-1.5"
                            >
                              <KeyRound className="w-3.5 h-3.5 text-slate-500" />
                              <span>Set Password</span>
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* VIEW 5: CLINIC SETTINGS (OWNER ONLY) */}
      {activeTab === 'settings' && (
        <div className="space-y-6">
          {/* Header Card */}
          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 sm:p-7">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <div className="p-2.5 rounded-2xl bg-teal-50 border border-teal-200/80 text-teal-700">
                    <Settings className="w-5 h-5" />
                  </div>
                  <div>
                    <h2 className="text-lg font-black text-slate-900 tracking-tight">
                      Clinic Settings & Configuration
                    </h2>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Configure your clinic profile, operating timezone, consultation estimates, and session policies.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {settingsSuccess && (
            <div className="p-4 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>{settingsSuccess}</span>
            </div>
          )}

          {settingsError && (
            <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
              <span>{settingsError}</span>
            </div>
          )}

          <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-6 sm:p-8">
            <form onSubmit={handleSaveClinicSettings} className="space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {/* Clinic Name */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Name *
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={100}
                    value={settingsName}
                    onChange={(e) => setSettingsName(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  />
                  <p className="text-[11px] text-slate-400 mt-1">Appears on patient status links, slips, and posters.</p>
                </div>

                {/* Read-Only Slug */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider flex items-center gap-1.5">
                    <span>Clinic URL Slug</span>
                    <Lock className="w-3.5 h-3.5 text-amber-600" />
                  </label>
                  <div className="relative">
                    <input
                      type="text"
                      readOnly
                      disabled
                      value={settingsSlug}
                      className="w-full px-4 py-2.5 rounded-xl border border-slate-200 bg-slate-100 text-xs font-mono font-bold text-slate-500 cursor-not-allowed select-all"
                    />
                    <span className="absolute right-3 top-2.5 text-[10px] font-bold text-amber-700 bg-amber-100 px-2 py-0.5 rounded-full">
                      Locked (QR Protected)
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">
                    Slug cannot be changed to prevent breaking previously printed QR posters and cards.
                  </p>
                </div>

                {/* Contact Phone */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Phone Number
                  </label>
                  <input
                    type="tel"
                    placeholder="e.g. +91 99999 00001"
                    value={settingsPhone}
                    onChange={(e) => setSettingsPhone(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  />
                  <p className="text-[11px] text-slate-400 mt-1">Shown to patients for front desk assistance.</p>
                </div>

                {/* Clinic Physical Address */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Physical Address
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. 101 Medical Enclave, Opp. Civil Hospital"
                    value={settingsAddress}
                    onChange={(e) => setSettingsAddress(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  />
                  <p className="text-[11px] text-slate-400 mt-1">Required to complete pilot readiness onboarding.</p>
                </div>

                {/* Operating Timezone */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Clinic Timezone *
                  </label>
                  <select
                    value={settingsTimezone}
                    onChange={(e) => setSettingsTimezone(e.target.value)}
                    disabled={savingSettings}
                    className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                  >
                    {IANA_TIMEZONES.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </select>
                  <p className="text-[11px] text-amber-700 font-medium mt-1">
                    ⚠️ Changing timezone is blocked while active appointments exist today.
                  </p>
                </div>

                {/* Average Consultation Minutes */}
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Average Consultation Duration (1–120 Mins) *
                  </label>
                  <div className="flex items-center gap-3">
                    <input
                      type="number"
                      required
                      min={1}
                      max={120}
                      value={settingsAvgMins}
                      onChange={(e) => setSettingsAvgMins(Number(e.target.value))}
                      disabled={savingSettings}
                      className="w-28 px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                    />
                    <span className="text-xs text-slate-500">minutes per patient</span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">
                    Used to calculate estimated patient wait times when less than 3 consultations have completed today.
                  </p>
                </div>

                {/* Receptionist Idle Inactivity Minutes */}
                <div className="md:col-span-2">
                  <label className="text-xs font-bold text-slate-700 block mb-1.5 uppercase tracking-wider">
                    Receptionist Inactivity Auto-Logout Timeout (15–480 Mins) *
                  </label>
                  <div className="flex items-center gap-3">
                    <input
                      type="number"
                      required
                      min={15}
                      max={480}
                      value={settingsIdleMins}
                      onChange={(e) => setSettingsIdleMins(Number(e.target.value))}
                      disabled={savingSettings}
                      className="w-28 px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none disabled:bg-slate-50"
                    />
                    <span className="text-xs text-slate-500">minutes of inactivity before auto-logout (default 120)</span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">
                    Protects patient privacy at shared front desk computers. The doctor portal session timeout remains fixed at 60 minutes.
                  </p>
                </div>
              </div>

              <div className="pt-4 border-t border-slate-100 flex items-center justify-end gap-3">
                <button
                  type="submit"
                  disabled={savingSettings}
                  className="px-6 py-3 rounded-xl bg-teal-600 hover:bg-teal-700 active:bg-teal-800 text-white font-bold text-xs shadow-md transition disabled:opacity-50 flex items-center gap-2 min-h-[44px]"
                >
                  {savingSettings ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
                  <span>Save Clinic Settings</span>
                </button>
              </div>
            </form>
          </div>

          {/* Session Security Card */}
          <div className="bg-white rounded-3xl border border-rose-200 shadow-sm p-6 sm:p-7">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h3 className="text-sm font-extrabold text-rose-950 flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-rose-600" />
                  Global Session Security & Revocation
                </h3>
                <p className="text-xs text-slate-500 mt-1 leading-relaxed">
                  Lost a device or suspect compromised credentials? Invalidate all active browser sessions and refresh tokens immediately.
                </p>
              </div>

              <button
                onClick={() => setShowLogoutAllModal(true)}
                className="px-4 py-2.5 rounded-xl border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-xs transition shrink-0 min-h-[44px]"
              >
                Log Out All Devices
              </button>
            </div>
          </div>
        </div>
      )}

      {/* PHASE 5: UPI SETTINGS MODAL (Requires password re-verification) */}
      {showUpiModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4 animate-scale-up">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-base font-extrabold text-slate-900">Direct UPI Settings</h3>
                <p className="text-xs text-slate-400">Patients will pay directly to this UPI address</p>
              </div>
              <button onClick={() => setShowUpiModal(false)} className="text-slate-400 hover:text-slate-600 text-lg font-bold">
                &times;
              </button>
            </div>

            {upiError && (
              <div className="p-3.5 rounded-xl bg-red-50 text-red-700 border border-red-200 text-xs">
                {upiError}
              </div>
            )}

            <form onSubmit={handleSaveUpiSettings} className="space-y-3.5">
              {/* Enable Toggle */}
              <div className="flex items-center justify-between p-3.5 rounded-2xl bg-slate-50 border border-slate-200">
                <div>
                  <span className="text-xs font-bold text-slate-800 block">Enable UPI Pay Button</span>
                  <span className="text-[11px] text-slate-400 block">Shows "Pay via UPI app" on patient page</span>
                </div>
                <input
                  type="checkbox"
                  checked={upiEnabled}
                  onChange={(e) => setUpiEnabled(e.target.checked)}
                  className="w-5 h-5 rounded text-teal-600 focus:ring-teal-500"
                />
              </div>

              {/* UPI ID */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  UPI ID (VPA) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. clinic.care@okaxis or dr.rohit@hdfcbank"
                  value={upiId}
                  onChange={(e) => setUpiId(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
                <p className="text-[10px] text-slate-400 mt-1">
                  💡 Recommendation: Use a merchant/business UPI ID so transactions show your clinic name.
                </p>
              </div>

              {/* Payee Legal Name */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Payee Legal Name (As in Bank) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Dr. Rohit Sharma or Metro Life Healthcare"
                  value={upiPayeeName}
                  onChange={(e) => setUpiPayeeName(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              {/* Warning Banner */}
              <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-amber-800 text-[11px] flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <span>Warning: Patients will send consultation payments directly to this UPI ID. Ensure accuracy.</span>
              </div>

              {/* Re-enter Password for Security */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Re-enter Account Password *
                </label>
                <input
                  type="password"
                  required
                  placeholder="Your login password for verification"
                  value={upiPassword}
                  onChange={(e) => setUpiPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
                <p className="text-[10px] text-slate-400 mt-1">
                  Account will be temporarily locked after 5 failed password attempts.
                </p>
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowUpiModal(false)}
                  className="px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingUpi}
                  className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center gap-1.5"
                >
                  {savingUpi ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
                  <span>Save UPI Settings</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* PHASE 5: PAYMENT REVERSAL MODAL */}
      {reverseItem && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4 animate-scale-up">
            <div className="border-b border-slate-100 pb-3">
              <span className="text-[11px] font-bold text-red-600 uppercase tracking-wider">Owner Action</span>
              <h3 className="text-base font-extrabold text-slate-900 mt-0.5">Reverse Mistaken Payment</h3>
              <p className="text-xs text-slate-500 mt-1">
                Token #{reverseItem.token_number} &bull; {reverseItem.patient_name} (₹{reverseItem.bill_amount.toFixed(2)})
              </p>
            </div>

            <div className="p-3 bg-red-50 rounded-xl border border-red-200 text-red-800 text-[11px]">
              Reversing this payment will return the appointment to <strong>Done (Unpaid)</strong> status, allowing you to edit the bill or the receptionist to re-collect payment. This action is permanently audit-logged.
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-bold text-slate-700">Reason for Reversal *</label>
              <textarea
                rows={3}
                required
                placeholder="e.g. Wrong patient marked paid, cash refund issued to patient"
                value={reverseReason}
                onChange={(e) => setReverseReason(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-red-500 focus:outline-none"
              />
            </div>

            <div className="pt-2 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setReverseItem(null)}
                className="px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmReverse}
                disabled={reversingPayment || reverseReason.trim().length < 5}
                className="px-5 py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center gap-1.5"
              >
                {reversingPayment ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RotateCcw className="w-3.5 h-3.5" />}
                <span>Confirm Reversal</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* PHASE 6: NOTIFICATION SETTINGS & TEST MODAL */}
      {showNotifModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-lg w-full p-6 shadow-2xl border border-slate-200 space-y-5 animate-scale-up max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
                  <Bell className="w-5 h-5 text-teal-600" />
                  SMS & WhatsApp Notifications
                </h3>
                <p className="text-xs text-slate-400">Configure queue alerts & platform messaging</p>
              </div>
              <button onClick={() => setShowNotifModal(false)} className="text-slate-400 hover:text-slate-600 text-lg font-bold">
                &times;
              </button>
            </div>

            {notifError && (
              <div className="p-3.5 rounded-xl bg-red-50 text-red-700 border border-red-200 text-xs">
                {notifError}
              </div>
            )}

            <form onSubmit={handleSaveNotificationSettings} className="space-y-4">
              {/* Channel Toggles */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 flex items-center justify-between">
                  <div>
                    <span className="text-xs font-bold text-slate-800 block">WhatsApp Alerts</span>
                    <span className="text-[10px] text-slate-400">Opted-in patients only</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={notifyWhatsapp}
                    onChange={(e) => setNotifyWhatsapp(e.target.checked)}
                    className="w-5 h-5 rounded text-teal-600 focus:ring-teal-500 cursor-pointer"
                  />
                </div>

                <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 flex items-center justify-between">
                  <div>
                    <span className="text-xs font-bold text-slate-800 block">SMS Gateway</span>
                    <span className="text-[10px] text-slate-400">DLT compliant SMS</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={notifySms}
                    onChange={(e) => setNotifySms(e.target.checked)}
                    className="w-5 h-5 rounded text-teal-600 focus:ring-teal-500 cursor-pointer"
                  />
                </div>
              </div>

              {/* Threshold Ahead */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  "Approaching Turn" Alert Threshold
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min="1"
                    max="10"
                    value={notifyThreshold}
                    onChange={(e) => setNotifyThreshold(Number(e.target.value))}
                    className="w-24 px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-bold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none"
                  />
                  <span className="text-xs text-slate-500">patients ahead of them in queue (default 2)</span>
                </div>
              </div>

              {/* Daily Cap */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Daily Notification Cap
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min="10"
                    max="1000"
                    value={dailyCap}
                    onChange={(e) => setDailyCap(Number(e.target.value))}
                    className="w-24 px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-bold text-slate-800 focus:ring-2 focus:ring-teal-500 focus:outline-none"
                  />
                  <span className="text-xs text-slate-500">max messages sent per clinic per day</span>
                </div>
              </div>

              <div className="pt-2 flex justify-end">
                <button
                  type="submit"
                  disabled={savingNotif}
                  className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center gap-1.5"
                >
                  {savingNotif ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                  <span>Save Notification Preferences</span>
                </button>
              </div>
            </form>

            {/* Test Message Section */}
            <div className="pt-4 border-t border-slate-100 space-y-3">
              <h4 className="text-xs font-extrabold text-slate-900 uppercase tracking-wider">
                Send Test Message
              </h4>
              <p className="text-[11px] text-slate-400">
                Verify provider connectivity by sending a test alert to your phone.
              </p>

              {testResult && (
                <div className={`p-2.5 rounded-xl text-xs ${
                  testResult.startsWith('Success') ? 'bg-emerald-50 text-emerald-800 border border-emerald-200' : 'bg-red-50 text-red-700 border border-red-200'
                }`}>
                  {testResult}
                </div>
              )}

              <div className="flex items-center gap-2">
                <input
                  type="tel"
                  placeholder="e.g. 9876543210"
                  value={testPhone}
                  onChange={(e) => setTestPhone(e.target.value)}
                  className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
                <select
                  value={testChannel}
                  onChange={(e: any) => setTestChannel(e.target.value)}
                  className="px-3 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none"
                >
                  <option value="whatsapp">WhatsApp</option>
                  <option value="sms">SMS</option>
                </select>
                <button
                  type="button"
                  onClick={handleSendTestNotification}
                  disabled={testingNotif || !testPhone.trim()}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold transition disabled:opacity-50 flex items-center gap-1"
                >
                  {testingNotif ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                  <span>Send Test</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* STAFF CREATION MODAL */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4 animate-scale-in">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <UserPlus className="w-5 h-5 text-teal-600" />
                <h3 className="font-extrabold text-sm text-slate-900">Add Receptionist Account</h3>
              </div>
              <button
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-600 font-bold px-1"
              >
                &times;
              </button>
            </div>

            {staffError && (
              <div className="p-3 bg-red-50 rounded-xl border border-red-200 text-red-700 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />
                <span>{staffError}</span>
              </div>
            )}

            <form onSubmit={handleAddStaff} className="space-y-3.5">
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Staff Full Name *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Priya Sharma"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Staff Email Address *</label>
                <input
                  type="email"
                  required
                  placeholder="e.g. reception@clinic.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Temporary Password *</label>
                <input
                  type="password"
                  required
                  minLength={10}
                  placeholder="Minimum 10 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Phone Number (Optional)</label>
                <input
                  type="tel"
                  placeholder="e.g. +91 99999 00010"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creatingStaff}
                  className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center gap-1.5"
                >
                  {creatingStaff ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
                  <span>Create Staff Account</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* DEACTIVATE CONFIRMATION MODAL */}
      {deactivateModalStaff && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4 animate-scale-in">
            <div className="w-12 h-12 rounded-2xl bg-rose-50 text-rose-600 flex items-center justify-center border border-rose-200">
              <UserX className="w-6 h-6" />
            </div>

            <div>
              <h3 className="text-base font-extrabold text-slate-900">
                Deactivate {deactivateModalStaff.full_name}?
              </h3>
              <p className="text-xs text-slate-500 mt-1 leading-relaxed">
                Deactivating this receptionist account takes effect immediately. Their active session will be revoked, and they will be barred from logging in or performing any front desk actions.
              </p>
            </div>

            <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500">Name:</span>
                <span className="font-bold text-slate-800">{deactivateModalStaff.full_name}</span>
              </div>
              {deactivateModalStaff.email && (
                <div className="flex justify-between">
                  <span className="text-slate-500">Login Email:</span>
                  <span className="font-mono text-slate-700">{deactivateModalStaff.email}</span>
                </div>
              )}
            </div>

            <div className="flex items-center gap-2 pt-2">
              <button
                type="button"
                onClick={() => setDeactivateModalStaff(null)}
                className="flex-1 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => handleToggleStaffStatus(deactivateModalStaff)}
                disabled={staffActionLoading === deactivateModalStaff.id}
                className="flex-1 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center justify-center gap-1.5"
              >
                {staffActionLoading === deactivateModalStaff.id ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <UserX className="w-3.5 h-3.5" />
                )}
                <span>Confirm Deactivate</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* SET PASSWORD MODAL */}
      {passwordModalStaff && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4 animate-scale-in">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-xl bg-teal-50 text-teal-700 border border-teal-200">
                  <KeyRound className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-extrabold text-slate-900">Set Staff Password</h3>
                  <p className="text-xs text-slate-500">{passwordModalStaff.full_name}</p>
                </div>
              </div>
              <button
                onClick={() => setPasswordModalStaff(null)}
                className="text-slate-400 hover:text-slate-600 font-bold px-1"
              >
                &times;
              </button>
            </div>

            {passwordError && (
              <div className="p-3 bg-red-50 rounded-xl border border-red-200 text-red-700 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />
                <span>{passwordError}</span>
              </div>
            )}

            <form onSubmit={handleSetStaffPassword} className="space-y-3.5">
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  New Receptionist Password *
                </label>
                <input
                  type="password"
                  required
                  minLength={10}
                  placeholder="Minimum 10 characters"
                  value={newStaffPassword}
                  onChange={(e) => setNewStaffPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
                <p className="text-[11px] text-slate-400 mt-1">Must be at least 10 characters.</p>
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Re-enter Your Owner Password *
                </label>
                <input
                  type="password"
                  required
                  placeholder="Enter your doctor account password"
                  value={ownerAuthPassword}
                  onChange={(e) => setOwnerAuthPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none"
                />
                <p className="text-[11px] text-slate-400 mt-1">
                  Security verification required. 5 failed attempts locks settings for 15 minutes.
                </p>
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setPasswordModalStaff(null)}
                  className="px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={settingPassword}
                  className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center gap-1.5"
                >
                  {settingPassword ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <KeyRound className="w-3.5 h-3.5" />}
                  <span>Update Password</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* LOGOUT ALL DEVICES CONFIRMATION MODAL */}
      {showLogoutAllModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4 animate-scale-in">
            <div className="w-12 h-12 rounded-2xl bg-rose-50 text-rose-600 flex items-center justify-center border border-rose-200">
              <AlertTriangle className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-base font-extrabold text-slate-900">
                Log Out of All Devices?
              </h3>
              <p className="text-xs text-slate-500 mt-1 leading-relaxed">
                This will immediately revoke all active sessions across every computer, tablet, and mobile device. You and your staff will need to sign in again.
              </p>
            </div>
            <div className="flex items-center gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowLogoutAllModal(false)}
                disabled={loggingOutAll}
                className="flex-1 py-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50 transition min-h-[44px]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleLogoutAll}
                disabled={loggingOutAll}
                className="flex-1 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shadow-sm transition disabled:opacity-50 flex items-center justify-center gap-1.5 min-h-[44px]"
              >
                {loggingOutAll ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
                <span>Confirm Logout All</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* EDIT PATIENT DETAILS MODAL (DOCTOR) */}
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
