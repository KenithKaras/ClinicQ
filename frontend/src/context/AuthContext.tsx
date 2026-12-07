import React, { createContext, useContext, useEffect, useState } from 'react';
import { User, Session } from '@supabase/supabase-js';
import { supabase } from '../lib/supabase';
import { api } from '../lib/api';
import { Profile, Clinic, UserRole } from '../types';

interface AuthContextType {
  user: User | null;
  session: Session | null;
  profile: Profile | null;
  clinic: Clinic | null;
  role: UserRole | null;
  token: string | null;
  loading: boolean;
  login: (email: string, pass: string) => Promise<Profile | null>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [clinic, setClinic] = useState<Clinic | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const fetchProfileAndClinic = async (authToken?: string | null): Promise<Profile | null> => {
    try {
      const activeToken = authToken || session?.access_token;
      if (!activeToken) {
        setProfile(null);
        setClinic(null);
        return null;
      }

      // Load profile and clinic from backend GET /api/v1/auth/me instead of direct browser table reads
      const data = await api.getMyInfo(activeToken);

      if (!data || !data.user) {
        console.error('Error fetching profile from /api/v1/auth/me: empty response');
        setProfile(null);
        setClinic(null);
        return null;
      }

      const profileData: Profile = {
        id: data.user.id,
        clinic_id: data.user.clinic_id,
        role: data.user.role,
        full_name: data.user.full_name,
        phone: data.user.phone,
        is_active: data.user.is_active ?? true,
      };

      setProfile(profileData);
      setClinic(data.clinic as Clinic);
      return profileData;
    } catch (err) {
      console.error('Profile fetch exception from /api/v1/auth/me:', err);
      setProfile(null);
      setClinic(null);
      return null;
    }
  };

  useEffect(() => {
    // Initial session retrieval
    supabase.auth.getSession().then(({ data: { session } }) => {
      setSession(session);
      setUser(session?.user ?? null);
      if (session?.access_token) {
        fetchProfileAndClinic(session.access_token).finally(() => setLoading(false));
      } else {
        setLoading(false);
      }
    });

    // Listen to auth changes
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setSession(session);
      setUser(session?.user ?? null);
      if (session?.access_token) {
        fetchProfileAndClinic(session.access_token).finally(() => setLoading(false));
      } else {
        setProfile(null);
        setClinic(null);
        setLoading(false);
      }
    });

    return () => {
      subscription.unsubscribe();
    };
  }, []);

  const login = async (email: string, pass: string): Promise<Profile | null> => {
    setLoading(true);
    const { data, error } = await supabase.auth.signInWithPassword({
      email,
      password: pass,
    });

    if (error) {
      setLoading(false);
      throw error;
    }

    if (data.session) {
      setSession(data.session);
      setUser(data.user);
      const p = await fetchProfileAndClinic(data.session.access_token);
      try {
        await api.notifySessionStarted(data.session.access_token);
      } catch (e) {
        console.warn('Session start notification warning:', e);
      }
      setLoading(false);
      return p;
    }

    setLoading(false);
    return null;
  };

  const logout = async () => {
    await supabase.auth.signOut();
    setUser(null);
    setSession(null);
    setProfile(null);
    setClinic(null);
  };

  const refreshProfile = async () => {
    if (session?.access_token) {
      await fetchProfileAndClinic(session.access_token);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        session,
        profile,
        clinic,
        role: profile?.role ?? null,
        token: session?.access_token ?? null,
        loading,
        login,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
