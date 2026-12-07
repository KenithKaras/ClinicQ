import React, { useState } from 'react';
import { api } from '../lib/api';

interface EditPatientModalProps {
  appointmentId: string;
  initialName: string;
  initialPhone: string;
  token: string;
  onSuccess: (updated: { name: string; phone: string; masked_phone: string }) => void;
  onClose: () => void;
}

export const EditPatientModal: React.FC<EditPatientModalProps> = ({
  appointmentId,
  initialName,
  initialPhone,
  token,
  onSuccess,
  onClose,
}) => {
  const [name, setName] = useState<string>(initialName);
  const [phone, setPhone] = useState<string>(initialPhone);
  const [isSaving, setIsSaving] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    const trimmedName = name.trim();
    if (trimmedName.length < 2) {
      setErrorMsg('Patient name must be at least 2 characters.');
      return;
    }

    // Clean phone
    const cleanDigits = phone.replace(/\D/g, '');
    let finalPhone = phone.trim();
    if (cleanDigits.length === 10 && ['6', '7', '8', '9'].includes(cleanDigits[0])) {
      finalPhone = `+91${cleanDigits}`;
    } else if (cleanDigits.length === 12 && cleanDigits.startsWith('91')) {
      finalPhone = `+${cleanDigits}`;
    } else {
      setErrorMsg('Please enter a valid 10-digit Indian mobile number.');
      return;
    }

    setIsSaving(true);
    try {
      const res = await api.updatePatientDetails(
        appointmentId,
        { name: trimmedName, phone: finalPhone },
        token
      );
      onSuccess({
        name: res.patient_name,
        phone: res.patient_phone,
        masked_phone: res.masked_phone,
      });
      onClose();
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to update patient details. Please try again.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="edit-patient-title"
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in"
    >
      <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200">
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <h3 id="edit-patient-title" className="text-lg font-bold text-slate-800">
            Edit Patient Details
          </h3>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 p-1 rounded-lg"
          >
            ✕
          </button>
        </div>

        {errorMsg && (
          <div className="mb-4 bg-red-50 border border-red-200 text-red-700 text-sm p-3 rounded-xl flex items-start gap-2">
            <svg className="w-5 h-5 shrink-0 text-red-500 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
              Patient Full Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={isSaving}
              required
              minLength={2}
              maxLength={80}
              placeholder="e.g. Ramesh Kumar"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-800 text-sm outline-none transition disabled:bg-slate-100"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
              Mobile Number
            </label>
            <input
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              disabled={isSaving}
              required
              placeholder="e.g. 9876543210"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-800 text-sm outline-none transition disabled:bg-slate-100"
            />
            <p className="text-xs text-slate-500 mt-1">
              Enter 10-digit Indian mobile. If changed, pending alerts to old number are cancelled and re-sent to new number.
            </p>
          </div>

          <div className="flex gap-3 pt-2">
            <button
              type="submit"
              disabled={isSaving}
              className="flex-1 bg-teal-600 hover:bg-teal-700 active:bg-teal-800 disabled:opacity-50 text-white font-semibold py-2.5 px-4 rounded-xl shadow-sm transition min-h-[44px] flex items-center justify-center gap-2"
            >
              {isSaving ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Saving...
                </>
              ) : (
                'Save Changes'
              )}
            </button>
            <button
              type="button"
              onClick={onClose}
              disabled={isSaving}
              className="bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold py-2.5 px-4 rounded-xl transition min-h-[44px] flex items-center justify-center"
            >
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
