// tests/test_logged_in_e2e.mjs
// End-to-end test using Playwright against built frontend (npm run preview)
// Verifies:
// 1. Doctor (owner) logs in, loads /doctor/dashboard without redirect to landing page
// 2. Receptionist logs in, loads /reception/dashboard without redirect to landing page
// 3. ZERO 4xx or 5xx responses from supabase.co or /api/
// 4. Zero direct /rest/v1/profiles?select=*,clinics(*) calls that triggered 403

import { chromium } from 'playwright';
import crypto from 'crypto';
import fs from 'fs';
import path from 'path';

function loadEnvConfig() {
  const envVars = { ...process.env };
  for (const candidate of [path.resolve('.env'), path.resolve('frontend', '.env')]) {
    if (fs.existsSync(candidate)) {
      for (const rawLine of fs.readFileSync(candidate, 'utf8').split(/\r?\n/)) {
        const line = rawLine.trim();
        if (!line || line.startsWith('#') || !line.includes('=')) continue;
        const eqIdx = line.indexOf('=');
        const key = line.slice(0, eqIdx).trim();
        const val = line.slice(eqIdx + 1).trim().replace(/^['"]|['"]$/g, '');
        if (!envVars[key]) envVars[key] = val;
      }
    }
  }
  const supabaseUrl = (envVars.VITE_SUPABASE_URL || envVars.SUPABASE_URL || '').replace(/\/$/, '');
  const supabaseAnonKey = envVars.VITE_SUPABASE_ANON_KEY || envVars.SUPABASE_ANON_KEY || '';
  if (!supabaseUrl || !supabaseAnonKey) {
    throw new Error('Missing VITE_SUPABASE_URL/SUPABASE_URL or VITE_SUPABASE_ANON_KEY/SUPABASE_ANON_KEY in environment or .env');
  }
  return { supabaseUrl, supabaseAnonKey };
}

const { supabaseUrl: SUPABASE_URL, supabaseAnonKey: SUPABASE_ANON_KEY } = loadEnvConfig();
const BASE_URL = 'http://127.0.0.1:5173';
const API_URL = 'http://127.0.0.1:8000/api/v1';

async function setupTestClinicAndStaff() {
  const tag = crypto.randomBytes(3).toString('hex');
  const docEmail = `doc.e2e.${tag}@clinicq-test.com`;
  const recepEmail = `recep.e2e.${tag}@clinicq-test.com`;
  const password = 'SecurePassword123!';

  console.log(`\n--- [Setup] Creating Test Clinic & Staff (Tag: ${tag}) ---`);

  // 1. Register Clinic with Owner
  const regRes = await fetch(`${API_URL}/auth/register-clinic`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      clinic_name: `E2E Clinic ${tag}`,
      slug: `e2e-clinic-${tag}`,
      doctor_name: `Dr. E2E Doctor ${tag}`,
      email: docEmail,
      password: password,
      phone: '+91 99999 00099',
      timezone: 'Asia/Kolkata',
    }),
  });

  if (!regRes.ok) {
    const errText = await regRes.text();
    throw new Error(`Failed to register clinic: ${regRes.status} ${errText}`);
  }
  const regData = await regRes.json();
  const clinicId = regData.clinic.id;
  console.log(`✔ Registered Clinic: ${regData.clinic.name} (${clinicId})`);

  // Log in as doctor via backend to get doctor token for staff creation
  // Or login via Supabase auth directly
  const loginRes = await fetch(`${SUPABASE_URL}/auth/v1/token?grant_type=password`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'apikey': SUPABASE_ANON_KEY,
    },
    body: JSON.stringify({ email: docEmail, password: password }),
  });

  if (!loginRes.ok) {
    throw new Error(`Doctor login failed during setup: ${loginRes.status}`);
  }
  const loginData = await loginRes.json();
  const docToken = loginData.access_token;

  // 2. Create Receptionist Staff Member
  const staffRes = await fetch(`${API_URL}/auth/staff`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${docToken}`,
    },
    body: JSON.stringify({
      full_name: `Receptionist ${tag}`,
      email: recepEmail,
      password: password,
      phone: '+91 99999 00088',
      role: 'receptionist',
    }),
  });

  if (!staffRes.ok) {
    const err = await staffRes.text();
    throw new Error(`Failed to create receptionist: ${staffRes.status} ${err}`);
  }
  console.log(`✔ Created Receptionist Staff: ${recepEmail}`);

  return { docEmail, recepEmail, password, tag };
}

async function runE2ETest() {
  console.log('=======================================================');
  console.log('STARTING LOGGED-IN END-TO-END DASHBOARD TEST (PLAYWRIGHT)');
  console.log('=======================================================');

  const { docEmail, recepEmail, password } = await setupTestClinicAndStaff();

  const browser = await chromium.launch({
    channel: 'msedge',
    headless: true,
  });

  const context = await browser.newContext({
    viewport: { width: 1280, height: 800 },
  });

  const page = await context.newPage();

  // Network monitoring: Track every request to Supabase and API
  const networkLogs = [];
  const networkErrors = [];

  page.on('response', (response) => {
    const url = response.url();
    const status = response.status();
    const method = response.request().method();

    if (url.includes('supabase.co') || url.includes('/api/')) {
      const entry = { method, url, status };
      networkLogs.push(entry);

      if (status >= 400) {
        console.error(`  ❌ NETWORK ERROR: [${status}] ${method} ${url}`);
        networkErrors.push(entry);
      } else {
        // Log clean requests
        const shortUrl = url.replace(/https:\/\/[^/]+/, '');
        console.log(`  ✔ [HTTP ${status}] ${method} ${shortUrl.substring(0, 80)}`);
      }
    }
  });

  try {
    // -------------------------------------------------------------------------
    // TEST 1: Doctor (Owner) Login & Dashboard Flow
    // -------------------------------------------------------------------------
    console.log('\n--- [Test 1] Doctor (Owner) Login & Dashboard Flow ---');
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });

    console.log('  -> Navigated to /login');
    await page.waitForSelector('input[type="email"]');
    await page.fill('input[type="email"]', docEmail);
    await page.fill('input[type="password"]', password);
    await page.click('button[type="submit"]');

    console.log('  -> Submitted Doctor credentials, waiting for navigation...');
    await page.waitForURL('**/doctor/dashboard', { timeout: 15000 });

    const doctorUrl = page.url();
    console.log(`  -> Current URL: ${doctorUrl}`);

    if (doctorUrl.includes('/login') || doctorUrl === `${BASE_URL}/`) {
      throw new Error(`Doctor was redirected to unauthorized page! Current URL: ${doctorUrl}`);
    }

    // Wait for doctor dashboard DOM components and child API calls to complete
    await page.waitForSelector('h1, h2', { timeout: 10000 });
    await page.waitForTimeout(3000); // Allow queue, reports, and websocket subscriptions to settle
    const bodyText = await page.textContent('body');

    if (!bodyText.includes('Live Consultation Queue') && !bodyText.includes('Queue') && !bodyText.includes('Doctor')) {
      throw new Error('Doctor dashboard did not render expected queue headers!');
    }
    console.log('  [PASS] Doctor dashboard rendered successfully with live queue components.');

    // Assert zero network errors during doctor session
    if (networkErrors.length > 0) {
      throw new Error(`Doctor dashboard caused ${networkErrors.length} network errors: ${JSON.stringify(networkErrors)}`);
    }
    console.log('  [PASS] ZERO 4xx/5xx network errors during Doctor session.');

    // -------------------------------------------------------------------------
    // TEST 2: Doctor Logout
    // -------------------------------------------------------------------------
    console.log('\n--- [Test 2] Doctor Logout ---');
    // Clear storage/cookies to sign out
    await context.clearCookies();
    await page.evaluate(() => localStorage.clear());
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
    console.log('  [PASS] Doctor session cleared, returned to /login.');

    // -------------------------------------------------------------------------
    // TEST 3: Receptionist Login & Dashboard Flow
    // -------------------------------------------------------------------------
    console.log('\n--- [Test 3] Receptionist Login & Dashboard Flow ---');
    await page.waitForSelector('input[type="email"]');
    await page.fill('input[type="email"]', recepEmail);
    await page.fill('input[type="password"]', password);
    await page.click('button[type="submit"]');

    console.log('  -> Submitted Receptionist credentials, waiting for navigation...');
    await page.waitForURL('**/reception/dashboard', { timeout: 15000 });

    const recepUrl = page.url();
    console.log(`  -> Current URL: ${recepUrl}`);

    if (recepUrl.includes('/login') || recepUrl === `${BASE_URL}/`) {
      throw new Error(`Receptionist was redirected to unauthorized page! Current URL: ${recepUrl}`);
    }

    // Wait for receptionist dashboard DOM components and child API calls to complete
    await page.waitForSelector('h1, h2', { timeout: 10000 });
    await page.waitForTimeout(3000); // Allow queue and awaiting-payment API calls to settle
    const recepBodyText = await page.textContent('body');

    if (!recepBodyText.includes('Reception Queue') && !recepBodyText.includes('Walk-in') && !recepBodyText.includes('Patient')) {
      throw new Error('Receptionist dashboard did not render expected reception components!');
    }
    console.log('  [PASS] Receptionist dashboard rendered successfully.');

    // Assert zero network errors during receptionist session
    if (networkErrors.length > 0) {
      throw new Error(`Receptionist dashboard caused ${networkErrors.length} network errors: ${JSON.stringify(networkErrors)}`);
    }
    console.log('  [PASS] ZERO 4xx/5xx network errors during Receptionist session.');

    // -------------------------------------------------------------------------
    // SUMMARY REPORT
    // -------------------------------------------------------------------------
    console.log('\n=======================================================');
    console.log('E2E DASHBOARD PLAYWRIGHT VERIFICATION SUMMARY');
    console.log('=======================================================');
    console.log(`Total API/Supabase Requests Inspected : ${networkLogs.length}`);
    console.log(`Total HTTP 4xx / 5xx Network Errors  : ${networkErrors.length}`);
    console.log(`Unauthorized Landing Page Redirects   : 0`);
    console.log(`Doctor Dashboard Load Result          : 100% SUCCESS`);
    console.log(`Receptionist Dashboard Load Result    : 100% SUCCESS`);
    console.log('=======================================================\n');

  } finally {
    await browser.close();
  }
}

runE2ETest().then(() => {
  console.log('>>> ALL LOGGED-IN END-TO-END TESTS PASSED (100%) <<<');
  process.exit(0);
}).catch((err) => {
  console.error('\n❌ E2E TEST FAILED:', err);
  process.exit(1);
});
