import React from "react";
import { Link } from "react-router-dom";
import { ShieldCheck, ArrowLeft } from "lucide-react";

export const PrivacyPolicyPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 py-10 px-4 sm:px-6 lg:px-8">
      <div className="max-w-3xl mx-auto bg-white p-8 rounded-2xl shadow-sm border border-slate-200">
        <div className="flex items-center gap-3 mb-6 pb-6 border-b border-slate-100">
          <div className="h-10 w-10 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-600">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Privacy Policy</h1>
            <p className="text-xs text-slate-500">ClinicQ Patient Queue & Data Protection Notice • Last updated November 2026</p>
          </div>
        </div>

        <div className="space-y-6 text-sm leading-relaxed text-slate-600">
          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">1. Information We Collect</h2>
            <p>
              When you book an appointment or join a clinic queue via ClinicQ, we collect your name, phone number, and optional brief reason for consultation. This information is collected solely on behalf of the respective independent clinic.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">2. Purpose of Processing & Communications</h2>
            <p>
              Your contact details are used strictly to issue token numbers, track your position in the clinic waiting line, and send visit alerts (SMS or WhatsApp, where opt-in consent is provided). We never sell your personal data or use it for promotional marketing.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">3. WhatsApp & SMS Notifications</h2>
            <p>
              WhatsApp updates are sent only if you explicitly choose to opt in on the booking form. You may opt out at any time by replying STOP or requesting clinic staff to update your preferences.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">4. Data Retention & Right to Erasure</h2>
            <p>
              Patient visit records are retained according to the clinic's data retention policy (typically 12–24 months for medical continuity). In compliance with applicable privacy laws (DPDP / GDPR), you may request permanent anonymization or erasure of your identifiable information by contacting your clinic doctor.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">5. Security & Isolation</h2>
            <p>
              ClinicQ enforces multi-tenant Row Level Security (RLS) and end-to-end encryption. Each clinic's records are strictly isolated, and secrets (such as payment IDs and daily tokens) are cryptographically protected.
            </p>
          </section>
        </div>

        <div className="mt-8 pt-6 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <button 
            onClick={() => window.history.back()}
            className="inline-flex items-center gap-1.5 text-teal-600 font-medium hover:underline"
          >
            <ArrowLeft className="h-4 w-4" /> Go Back
          </button>
          <Link to="/terms" className="text-slate-600 hover:text-slate-900 underline">
            Terms of Service
          </Link>
        </div>
      </div>
    </div>
  );
};
