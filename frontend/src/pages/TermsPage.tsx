import React from "react";
import { Link } from "react-router-dom";
import { FileText, ArrowLeft } from "lucide-react";

export const TermsPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 py-10 px-4 sm:px-6 lg:px-8">
      <div className="max-w-3xl mx-auto bg-white p-8 rounded-2xl shadow-sm border border-slate-200">
        <div className="flex items-center gap-3 mb-6 pb-6 border-b border-slate-100">
          <div className="h-10 w-10 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-600">
            <FileText className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Terms of Service</h1>
            <p className="text-xs text-slate-500">ClinicQ Platform Terms of Use • Last updated November 2026</p>
          </div>
        </div>

        <div className="space-y-6 text-sm leading-relaxed text-slate-600">
          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">1. Scope of the Service</h2>
            <p>
              ClinicQ is a queue management and appointment tracking software platform provided to healthcare providers ("Clinics"). ClinicQ is not a medical provider and does not provide medical diagnoses, treatment, or clinical consultations.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">2. Token Numbers & Wait Times</h2>
            <p>
              Queue token numbers and estimated wait times are dynamic calculations based on real-time doctor progress and clinic conditions. Token numbers do not constitute a guaranteed appointment start time.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">3. Payments & Billing</h2>
            <p>
              ClinicQ facilitates billing records and direct peer-to-peer UPI intent links directly to the clinic's own designated bank or merchant UPI ID. ClinicQ is not a payment gateway, does not process payments, does not hold funds, and takes zero transaction fees.
            </p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900 mb-2">4. Acceptable Use</h2>
            <p>
              Users must provide accurate information when booking tokens. Submitting false bookings, automated spam, or attempting unauthorized access to clinic systems is strictly prohibited and subject to legal action.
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
          <Link to="/privacy" className="text-slate-600 hover:text-slate-900 underline">
            Privacy Policy
          </Link>
        </div>
      </div>
    </div>
  );
};
