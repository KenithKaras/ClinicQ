# ClinicQ Database Backup & Point-In-Time Recovery (PITR) Runbook

## 1. Automated Supabase Backups
ClinicQ runs on Supabase (PostgreSQL 17, Region: `ap-south-1` Mumbai).
- **Daily Physical Backups**: Taken automatically every 24 hours and retained for 7 to 30 days depending on the project tier.
- **Point-In-Time Recovery (PITR)**:
  - Continuously streams Postgres Write-Ahead Logs (WAL) to private storage.
  - Allows restoring the database to any exact second (UTC) within the retention window (e.g., immediately before an accidental schema migration or data corruption incident).

---

## 2. Manual Logical Backups (CLI)

Run manual schema and data dumps prior to major version releases or schema modifications:

### Prerequisite
```bash
npx supabase login
```

### Full Database Backup (Schema + Roles + Data)
```bash
npx supabase db dump --project-ref YOUR-PROJECT-REF -f "clinicq_full_$(date +%Y%m%d_%H%M%S).sql"
```

### Data-Only Backup (Audit Logs, Patients, Appointments, Payments)
```bash
npx supabase db dump --project-ref YOUR-PROJECT-REF --data-only -f "clinicq_data_$(date +%Y%m%d_%H%M%S).sql"
```

### Secure Storage
Encrypt the backup file before long-term archiving:
```bash
gpg -c clinicq_data_*.sql
```

---

## 3. Restore Procedure (Tested Step-by-Step)

### Scenario A: Rollback via Supabase Dashboard (PITR)
1. Navigate to **Supabase Dashboard** -> Project Settings -> Backups.
2. Select **Point-In-Time Recovery**.
3. Specify the target date and time down to the minute.
4. Click **Restore Database**. Supabase clones the state to a new or existing database instance with zero data loss.

### Scenario B: Restoring to a Fresh Staging or Disaster Recovery Project
1. Provision target Supabase project (e.g. `clinicq-staging`).
2. Run database migrations to ensure schema consistency:
   ```bash
   export SUPABASE_PROJECT_REF="target_project_ref"
   export SUPABASE_ACCESS_TOKEN="your_access_token"
   python scripts/migrate.py
   ```
3. Restore the logical data dump:
   ```bash
   psql "$TARGET_DATABASE_URL" -f clinicq_data_*.sql
   ```
4. Verify RLS policies and row counts:
   ```sql
   SELECT count(*) FROM public.clinics;
   SELECT count(*) FROM public.appointments;
   SELECT count(*) FROM public.payments;
   ```
5. Test public queue view:
   ```bash
   curl -I https://api.clinicq.com/api/v1/health
   ```
