import React from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Activity, LogOut, User as UserIcon, ShieldCheck } from 'lucide-react';

export const Navbar: React.FC = () => {
  const { user, profile, clinic, role, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  // Hide global navbar on TV display & patient status pages for clean immersion
  if (
    location.pathname.startsWith('/queue') ||
    location.pathname.startsWith('/live') ||
    location.pathname.startsWith('/status') ||
    location.pathname.startsWith('/c/')
  ) {
    return null;
  }

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-100 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        {/* Brand Logo */}
        <Link to="/" className="flex items-center gap-2.5 group">
          <div className="w-10 h-10 rounded-xl bg-teal-600 flex items-center justify-center text-white shadow-md shadow-teal-600/20 group-hover:bg-teal-700 transition">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <span className="text-xl font-bold tracking-tight text-slate-900">
              Clinic<span className="text-teal-600">Q</span>
            </span>
            <span className="block text-[10px] text-slate-400 font-medium tracking-wide uppercase">
              Smart Clinic Queue
            </span>
          </div>
        </Link>

        {/* Right Nav */}
        <div className="flex items-center gap-3">
          {user && profile ? (
            <div className="flex items-center gap-4">
              <div className="text-right hidden sm:block">
                <div className="text-sm font-semibold text-slate-800">{profile.full_name}</div>
                <div className="text-xs text-slate-500 flex items-center justify-end gap-1">
                  <span>{clinic?.name || 'Clinic'}</span>
                  <span className="inline-block w-1 h-1 rounded-full bg-slate-300"></span>
                  <span className="capitalize font-medium text-teal-600">{role}</span>
                </div>
              </div>

              {/* Role Badge */}
              <span className={`px-2.5 py-1 text-xs font-semibold rounded-full flex items-center gap-1 ${
                role === 'owner' 
                  ? 'bg-teal-50 text-teal-700 border border-teal-200' 
                  : 'bg-blue-50 text-blue-700 border border-blue-200'
              }`}>
                {role === 'owner' ? <ShieldCheck className="w-3.5 h-3.5" /> : <UserIcon className="w-3.5 h-3.5" />}
                {role === 'owner' ? 'Doctor (Owner)' : 'Receptionist'}
              </span>

              {/* Logout Button */}
              <button
                onClick={handleLogout}
                className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition"
                title="Sign Out"
              >
                <LogOut className="w-5 h-5" />
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-3">
              <Link
                to="/login"
                className="text-sm font-medium text-slate-600 hover:text-teal-600 transition px-3 py-2"
              >
                Staff Login
              </Link>
              <Link
                to="/signup"
                className="text-sm font-medium bg-teal-600 hover:bg-teal-700 text-white px-4 py-2 rounded-xl shadow-sm transition"
              >
                Register Clinic
              </Link>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
