import React from 'react';
import { Link } from 'react-router-dom';
import { 
  QrCode, 
  Clock, 
  ShieldCheck, 
  ArrowRight,
  CheckCircle2,
  Users,
  Stethoscope,
  HeartHandshake,
  Lock,
  Smartphone,
  Tv
} from 'lucide-react';

export const LandingPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-slate-50 flex flex-col justify-between">
      {/* 1. Hero Section */}
      <section className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 pt-14 pb-16 text-center">
        <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-xs font-semibold mb-6">
          <ShieldCheck className="w-3.5 h-3.5 text-teal-600" />
          <span>Patient Queue & Digital Token System</span>
        </div>

        <h1 className="text-3xl sm:text-5xl lg:text-6xl font-extrabold text-slate-900 tracking-tight leading-tight max-w-4xl mx-auto">
          Calm, transparent clinic waiting rooms with zero app downloads.
        </h1>

        <p className="mt-5 text-base sm:text-lg text-slate-600 max-w-2xl mx-auto leading-relaxed">
          Patients scan today's clinic QR code, track their live queue position on their phone, and pay directly via UPI or cash.
        </p>

        <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-3">
          <Link
            to="/register"
            className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-7 py-3.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-bold text-sm shadow-md shadow-teal-600/20 transition"
          >
            <span>Register Your Clinic</span>
            <ArrowRight className="w-4 h-4" />
          </Link>

          <Link
            to="/login"
            className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-white hover:bg-slate-100 text-slate-700 font-bold text-sm border border-slate-200 shadow-sm transition"
          >
            <span>Staff Sign In</span>
          </Link>
        </div>
      </section>

      {/* 2. How It Works (3 Steps) */}
      <section className="bg-white border-y border-slate-200/80 py-16">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900">How ClinicQ Works</h2>
            <p className="text-xs sm:text-sm text-slate-500 mt-2">No complicated setup. Running in minutes at your reception desk.</p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {/* Step 1 */}
            <div className="p-6 rounded-2xl bg-slate-50 border border-slate-200 relative">
              <div className="w-10 h-10 rounded-xl bg-teal-600 text-white font-black text-base flex items-center justify-center mb-4 shadow-sm shadow-teal-600/30">
                1
              </div>
              <h3 className="text-base font-bold text-slate-900 mb-1.5 flex items-center gap-2">
                <QrCode className="w-4 h-4 text-teal-600" />
                <span>Scan Daily QR</span>
              </h3>
              <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                Patients scan today's rotating QR poster at your front desk using any smartphone camera. No app download or sign-up needed.
              </p>
            </div>

            {/* Step 2 */}
            <div className="p-6 rounded-2xl bg-slate-50 border border-slate-200 relative">
              <div className="w-10 h-10 rounded-xl bg-teal-600 text-white font-black text-base flex items-center justify-center mb-4 shadow-sm shadow-teal-600/30">
                2
              </div>
              <h3 className="text-base font-bold text-slate-900 mb-1.5 flex items-center gap-2">
                <Clock className="w-4 h-4 text-teal-600" />
                <span>Live Status on Mobile</span>
              </h3>
              <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                Patients receive an instant live status link showing their token, number of patients ahead, and estimated wait time in real time.
              </p>
            </div>

            {/* Step 3 */}
            <div className="p-6 rounded-2xl bg-slate-50 border border-slate-200 relative">
              <div className="w-10 h-10 rounded-xl bg-teal-600 text-white font-black text-base flex items-center justify-center mb-4 shadow-sm shadow-teal-600/30">
                3
              </div>
              <h3 className="text-base font-bold text-slate-900 mb-1.5 flex items-center gap-2">
                <Smartphone className="w-4 h-4 text-teal-600" />
                <span>Direct UPI / Cash Settlement</span>
              </h3>
              <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                Patients tap to pay via any UPI app directly to the doctor's VPA, or hand cash to reception. Instant digital receipt on screen.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 3. Honest Benefit Cards (Patients, Receptionists, Doctors) */}
      <section className="py-16 max-w-6xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center max-w-2xl mx-auto mb-12">
          <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900">Tailored for Every Clinic Stakeholder</h2>
          <p className="text-xs sm:text-sm text-slate-500 mt-2">Built specifically for the realities of busy Indian outpatient practices.</p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Patients */}
          <div className="bg-white p-6 rounded-3xl border border-slate-200 shadow-sm flex flex-col justify-between">
            <div>
              <div className="w-10 h-10 rounded-2xl bg-teal-50 text-teal-600 flex items-center justify-center mb-4">
                <HeartHandshake className="w-5 h-5" />
              </div>
              <h3 className="text-base font-bold text-slate-900 mb-1">For Patients</h3>
              <p className="text-xs text-slate-500 mb-4">Calm and predictable waiting experience.</p>
              <ul className="space-y-2.5 text-xs text-slate-700">
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Zero app download; opens directly in browser</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Live estimated wait time & real queue position</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Freedom to step outside instead of sitting in crowded halls</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Instant digital receipt saved on phone</span>
                </li>
              </ul>
            </div>
          </div>

          {/* Receptionists */}
          <div className="bg-white p-6 rounded-3xl border border-slate-200 shadow-sm flex flex-col justify-between">
            <div>
              <div className="w-10 h-10 rounded-2xl bg-teal-50 text-teal-600 flex items-center justify-center mb-4">
                <Users className="w-5 h-5" />
              </div>
              <h3 className="text-base font-bold text-slate-900 mb-1">For Receptionists</h3>
              <p className="text-xs text-slate-500 mb-4">Fast desk workflow with zero chaos.</p>
              <ul className="space-y-2.5 text-xs text-slate-700">
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>One-tap booking approval and token assignment</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Instant walk-in registration with optional phone</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Clear awaiting-payment list for instant reconciling</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Audio chime alerts for new arrivals</span>
                </li>
              </ul>
            </div>
          </div>

          {/* Doctors */}
          <div className="bg-white p-6 rounded-3xl border border-slate-200 shadow-sm flex flex-col justify-between">
            <div>
              <div className="w-10 h-10 rounded-2xl bg-teal-50 text-teal-600 flex items-center justify-center mb-4">
                <Stethoscope className="w-5 h-5" />
              </div>
              <h3 className="text-base font-bold text-slate-900 mb-1">For Doctors</h3>
              <p className="text-xs text-slate-500 mb-4">Uninterrupted focus on patient care.</p>
              <ul className="space-y-2.5 text-xs text-slate-700">
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>1-click "Call Next" directly from consultation desk</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>No payment gateway account or 2-3% fee cuts</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Daily, weekly, and monthly revenue accounting</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                  <span>Live TV display mode for waiting room monitors</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* 4. Honest Privacy & Security Note */}
      <section className="bg-slate-900 text-white py-14">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-6 pb-8 border-b border-slate-800">
            <div>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-900/60 text-teal-300 text-xs font-semibold mb-2 border border-teal-800">
                <Lock className="w-3.5 h-3.5" />
                <span>Security & DPDP Privacy Architecture</span>
              </div>
              <h3 className="text-xl sm:text-2xl font-bold">Built with Zero-Knowledge Financial Security</h3>
            </div>
          </div>

          <div className="mt-8 grid grid-cols-1 sm:grid-cols-3 gap-6 text-xs sm:text-sm text-slate-300">
            <div>
              <span className="font-bold text-white block mb-1">Zero Gateway Keys</span>
              <p className="text-slate-400 text-xs leading-relaxed">
                ClinicQ never handles, proxies, or holds payment funds. Patients pay directly to your doctor VPA using Indian UPI deep links. We store zero banking credentials.
              </p>
            </div>

            <div>
              <span className="font-bold text-white block mb-1">Data Minimization (DPDP)</span>
              <p className="text-slate-400 text-xs leading-relaxed">
                We collect only minimal information needed for queue routing (first name, phone, reason). No Electronic Health Records (EHR) or medical histories are stored.
              </p>
            </div>

            <div>
              <span className="font-bold text-white block mb-1">PostgreSQL Tenant Isolation</span>
              <p className="text-slate-400 text-xs leading-relaxed">
                Every database table is protected by Row Level Security (RLS). Cross-clinic access is physically denied at the database engine level.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 5. Minimal Footer */}
      <footer className="bg-white border-t border-slate-200 py-8">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-500">
          <div className="flex items-center gap-2">
            <span className="font-extrabold text-slate-800 text-sm">ClinicQ</span>
            <span>&bull;</span>
            <span>Simple, secure queue management for independent clinics</span>
          </div>

          <div className="flex items-center gap-5">
            <Link to="/privacy" className="hover:text-slate-900 transition">Privacy Policy</Link>
            <Link to="/terms" className="hover:text-slate-900 transition">Terms of Service</Link>
            <Link to="/login" className="hover:text-slate-900 transition">Staff Sign In</Link>
          </div>
        </div>
      </footer>
    </div>
  );
};