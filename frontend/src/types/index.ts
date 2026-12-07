export type UserRole = 'owner' | 'receptionist';

export type AppointmentStatus = 
  | 'Pending' 
  | 'Confirmed' 
  | 'Waiting' 
  | 'In consultation' 
  | 'Done' 
  | 'Paid' 
  | 'Cancelled' 
  | 'No-show';

export type TokenStatus = 
  | 'waiting' 
  | 'calling' 
  | 'in_consultation' 
  | 'done' 
  | 'cancelled' 
  | 'skipped';

export interface Clinic {
  id: string;
  name: string;
  slug: string;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  timezone: string;
  read_only?: boolean;
  subscription_status?: string;
  trial_ends_at?: string;
  upi_id?: string | null;
  upi_payee_name?: string | null;
  upi_enabled?: boolean;
  notify_sms_enabled?: boolean;
  notify_whatsapp_enabled?: boolean;
  notify_threshold_ahead?: number;
  daily_notification_cap?: number;
  avg_consultation_mins?: number;
  receptionist_idle_minutes?: number;
  onboarding_qr_opened?: boolean;
  onboarding_tv_opened?: boolean;
  onboarding_dismissed?: boolean;
  created_at?: string;
}

export interface Profile {
  id: string;
  clinic_id: string;
  role: UserRole;
  full_name: string;
  phone?: string | null;
  is_active: boolean;
  created_at?: string;
}

export interface QueueStatus {
  id: string;
  clinic_id: string;
  queue_date: string;
  current_token: number;
  total_tokens_issued: number;
  last_called_token_id?: string | null;
  updated_at?: string;
}

export interface Appointment {
  id: string;
  clinic_id: string;
  patient_id: string;
  patient_name: string;
  patient_phone: string;
  appointment_date: string;
  status: AppointmentStatus;
  reason?: string | null;
  bill_amount: number;
  access_token: string;
  token_id?: string | null;
  whatsapp_opt_in?: boolean;
  manual_resends_count?: number;
  has_failed_notification?: boolean;
  created_at: string;
}

export interface NotificationLogItem {
  id: string;
  appointment_id?: string | null;
  event_type: string;
  channel: 'whatsapp' | 'sms';
  recipient_phone_masked: string;
  patient_first_name: string;
  status: 'pending' | 'processing' | 'sent' | 'failed' | 'skipped';
  attempts: number;
  sent_at?: string | null;
  error_message?: string | null;
  created_at: string;
}

export interface StaffMember {
  id: string;
  clinic_id?: string;
  full_name: string;
  email?: string | null;
  role: UserRole;
  phone?: string | null;
  is_active: boolean;
  created_at: string;
}
