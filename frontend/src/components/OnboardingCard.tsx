import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api';

export interface OnboardingStatus {
  details_completed: boolean;
  receptionist_added: boolean;
  upi_setup: boolean;
  qr_opened: boolean;
  tv_opened: boolean;
  dismissed: boolean;
  is_all_completed: boolean;
  completed_count: number;
  total_count: number;
}

interface OnboardingCardProps {
  status: OnboardingStatus;
  slug: string;
  token: string;
  onRefresh: () => void;
  onOpenSettingsTab: () => void;
  onOpenStaffTab: () => void;
  onOpenUpiTab: () => void;
}

export const OnboardingCard: React.FC<OnboardingCardProps> = ({
  status,
  slug,
  token,
  onRefresh,
  onOpenSettingsTab,
  onOpenStaffTab,
  onOpenUpiTab,
}) => {
  const navigate = useNavigate();
  const [isDismissing, setIsDismissing] = useState<boolean>(false);

  if (status.dismissed || status.is_all_completed) {
    return null;
  }

  const handleDismiss = async () => {
    setIsDismissing(true);
    try {
      await api.dismissOnboarding(token);
      onRefresh();
    } catch (e) {
      console.warn('Failed to dismiss onboarding:', e);
    } finally {
      setIsDismissing(false);
    }
  };

  const handleOpenQr = async () => {
    try {
      await api.markOnboardingStep('qr_poster', token);
      onRefresh();
    } catch (e) {}
    navigate('/doctor/qr');
  };

  const handleOpenTv = async () => {
    try {
      await api.markOnboardingStep('tv_display', token);
      onRefresh();
    } catch (e) {}
    window.open(`/queue/${slug}`, '_blank');
  };

  const percentage = Math.round((status.completed_count / status.total_count) * 100);

  return (
    <div className="bg-gradient-to-r from-teal-50 to-emerald-50 border border-teal-200 rounded-2xl p-5 mb-6 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xl">🚀</span>
            <h3 className="text-base font-bold text-teal-950">
              Pilot Readiness Checklist
            </h3>
            <span className="text-xs bg-teal-100 text-teal-800 font-semibold px-2 py-0.5 rounded-full">
              {status.completed_count} of {status.total_count} Done
            </span>
          </div>
          <p className="text-xs text-teal-800 mt-1">
            Complete these essential milestones to prepare your clinic for patient check-ins.
          </p>
        </div>

        <button
          onClick={handleDismiss}
          disabled={isDismissing}
          className="text-xs text-teal-700 hover:text-teal-900 underline font-medium self-start sm:self-auto min-h-[44px] flex items-center"
        >
          {isDismissing ? 'Dismissing...' : 'Dismiss Checklist'}
        </button>
      </div>

      {/* Progress Bar */}
      <div className="w-full bg-teal-200/60 rounded-full h-2 mb-4 overflow-hidden">
        <div
          className="bg-teal-600 h-2 rounded-full transition-all duration-500 ease-out"
          style={{ width: `${percentage}%` }}
        />
      </div>

      {/* 5 Milestones Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
        {/* Step 1: Complete details */}
        <div
          onClick={!status.details_completed ? onOpenSettingsTab : undefined}
          className={`p-3 rounded-xl border flex items-start gap-2.5 transition ${
            status.details_completed
              ? 'bg-white/80 border-teal-200 text-slate-700'
              : 'bg-white border-amber-300 text-amber-900 shadow-sm cursor-pointer hover:border-amber-400'
          }`}
        >
          <span className="text-base">{status.details_completed ? '✅' : '⚪'}</span>
          <div>
            <p className="font-semibold">Clinic Details</p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {status.details_completed ? 'Address & phone set' : 'Add address & phone'}
            </p>
          </div>
        </div>

        {/* Step 2: Add receptionist */}
        <div
          onClick={!status.receptionist_added ? onOpenStaffTab : undefined}
          className={`p-3 rounded-xl border flex items-start gap-2.5 transition ${
            status.receptionist_added
              ? 'bg-white/80 border-teal-200 text-slate-700'
              : 'bg-white border-amber-300 text-amber-900 shadow-sm cursor-pointer hover:border-amber-400'
          }`}
        >
          <span className="text-base">{status.receptionist_added ? '✅' : '⚪'}</span>
          <div>
            <p className="font-semibold">Add Receptionist</p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {status.receptionist_added ? 'Staff member active' : 'Create front desk staff'}
            </p>
          </div>
        </div>

        {/* Step 3: Set up UPI (Optional) */}
        <div
          onClick={!status.upi_setup ? onOpenUpiTab : undefined}
          className={`p-3 rounded-xl border flex items-start gap-2.5 transition ${
            status.upi_setup
              ? 'bg-white/80 border-teal-200 text-slate-700'
              : 'bg-white border-slate-200 text-slate-700 cursor-pointer hover:border-teal-300'
          }`}
        >
          <span className="text-base">{status.upi_setup ? '✅' : '⚪'}</span>
          <div>
            <p className="font-semibold">Set Up UPI <span className="text-[10px] text-slate-500">(Optional)</span></p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {status.upi_setup ? 'Instant QR collection' : 'Configure UPI VPA'}
            </p>
          </div>
        </div>

        {/* Step 4: Open QR Poster */}
        <div
          onClick={handleOpenQr}
          className={`p-3 rounded-xl border flex items-start gap-2.5 transition ${
            status.qr_opened
              ? 'bg-white/80 border-teal-200 text-slate-700'
              : 'bg-white border-amber-300 text-amber-900 shadow-sm cursor-pointer hover:border-amber-400'
          }`}
        >
          <span className="text-base">{status.qr_opened ? '✅' : '⚪'}</span>
          <div>
            <p className="font-semibold">Print QR Poster</p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {status.qr_opened ? 'Poster inspected' : 'Open printable poster'}
            </p>
          </div>
        </div>

        {/* Step 5: Open TV Display */}
        <div
          onClick={handleOpenTv}
          className={`p-3 rounded-xl border flex items-start gap-2.5 transition ${
            status.tv_opened
              ? 'bg-white/80 border-teal-200 text-slate-700'
              : 'bg-white border-amber-300 text-amber-900 shadow-sm cursor-pointer hover:border-amber-400'
          }`}
        >
          <span className="text-base">{status.tv_opened ? '✅' : '⚪'}</span>
          <div>
            <p className="font-semibold">TV Display</p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {status.tv_opened ? 'Waiting display tested' : 'Launch waiting room TV'}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
