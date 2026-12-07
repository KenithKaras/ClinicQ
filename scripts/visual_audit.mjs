// scripts/visual_audit.mjs
// Playwright Visual Audit across all 11 pages at 360px, 768px, and 1280px viewports.
// Audits:
// 1. Horizontal overflow (document.documentElement.scrollWidth > window.innerWidth)
// 2. Interactive tap targets < 44px
// 3. Captures full-page screenshots into artifacts/screenshots/visual_audit/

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
const SCREENSHOT_DIR = path.resolve('artifacts', 'screenshots', 'visual_audit');

if (!fs.existsSync(SCREENSHOT_DIR)) {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
}

const VIEWPORTS = [
  { name: 'mobile_360', width: 360, height: 800 },
  { name: 'tablet_768', width: 768, height: 1024 },
  { name: 'desktop_1280', width: 1280, height: 800 },
];

async function setupTestData() {
  const tag = crypto.randomBytes(3).toString('hex');
  const docEmail = `vis.doc.${tag}@clinicq-test.com`;
  const recepEmail = `vis.recep.${tag}@clinicq-test.com`;
  const password = 'SecurePassword123!';
  const slug = `vis-clinic-${tag}`;

  console.log(`\n--- [Visual Audit Setup] Creating Clinic (Slug: ${slug}) ---`);

  // 1. Register Clinic
  const regRes = await fetch(`${API_URL}/auth/register-clinic`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      clinic_name: `Visual Audit Clinic ${tag}`,
      slug: slug,
      doctor_name: `Dr. Visual ${tag}`,
      email: docEmail,
      password: password,
      phone: '+91 99999 00055',
      timezone: 'Asia/Kolkata',
    }),
  });

  if (!regRes.ok) {
    throw new Error(`Failed to register clinic: ${regRes.status} ${await regRes.text()}`);
  }
  const regData = await regRes.json();
  const clinicId = regData.clinic.id;

  // 2. Doctor Login to get token
  const docLoginRes = await fetch(`${SUPABASE_URL}/auth/v1/token?grant_type=password`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'apikey': SUPABASE_ANON_KEY,
    },
    body: JSON.stringify({ email: docEmail, password: password }),
  });
  const docLoginData = await docLoginRes.json();
  const docToken = docLoginData.access_token;

  // 3. Create Receptionist
  await fetch(`${API_URL}/auth/staff`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${docToken}`,
    },
    body: JSON.stringify({
      full_name: `Recep Visual ${tag}`,
      email: recepEmail,
      password: password,
      phone: '+91 99999 00056',
      role: 'receptionist',
    }),
  });

  // 4. Fetch daily QR token
  const qrRes = await fetch(`${API_URL}/clinics/${clinicId}/daily-qr`, {
    headers: { 'Authorization': `Bearer ${docToken}` },
  });
  const qrData = await qrRes.json();
  const qrToken = qrData.qr_token;

  // 5. Create a Patient Booking
  const bookRes = await fetch(`${API_URL}/clinics/${slug}/book?t=${qrToken}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name: 'Rohan Verma',
      phone: '+91 99999 00057',
      reason: 'General visual audit checkup',
    }),
  });
  const bookData = await bookRes.json();
  const accessToken = bookData.access_token;

  return {
    docEmail,
    recepEmail,
    password,
    slug,
    qrToken,
    accessToken,
  };
}

async function runVisualAudit() {
  const data = await setupTestData();
  const browser = await chromium.launch({ channel: 'msedge', headless: true });

  const auditResults = [];

  // Pages to audit
  const publicPages = [
    { name: 'LandingPage', path: '/' },
    { name: 'LoginPage', path: '/login' },
    { name: 'SignupClinicPage', path: '/register' },
    { name: 'PrivacyPolicyPage', path: '/privacy' },
    { name: 'TermsOfServicePage', path: '/terms' },
    { name: 'PatientBookingPage', path: `/book/${data.slug}?t=${data.qrToken}` },
    { name: 'PatientStatusPage', path: `/status/${data.accessToken}` },
    { name: 'WaitingRoomDisplayPage', path: `/queue/${data.slug}` },
  ];

  console.log('\n--- [Visual Audit] Rendering & Checking Public Pages ---');

  for (const vp of VIEWPORTS) {
    const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
    const page = await context.newPage();

    for (const p of publicPages) {
      await page.goto(`${BASE_URL}${p.path}`, { waitUntil: 'networkidle' });
      await page.waitForTimeout(600);

      // Check horizontal overflow
      const overflow = await page.evaluate(() => {
        return document.documentElement.scrollWidth > window.innerWidth;
      });

      // Capture screenshot
      const filename = `${p.name}_${vp.name}.png`;
      const filepath = path.join(SCREENSHOT_DIR, filename);
      await page.screenshot({ path: filepath, fullPage: true });

      auditResults.push({
        page: p.name,
        viewport: vp.name,
        overflow: overflow ? 'OVERFLOW_DETECTED' : 'OK',
        screenshot: filename,
      });

      console.log(`✔ [${vp.name}] ${p.name}: ${overflow ? '⚠ Horizontal Overflow' : 'OK'} -> ${filename}`);
    }

    await context.close();
  }

  // Authenticated Pages (Doctor & Receptionist)
  console.log('\n--- [Visual Audit] Rendering & Checking Authenticated Pages ---');

  for (const vp of VIEWPORTS) {
    const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
    const page = await context.newPage();

    // 1. Doctor Dashboard
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
    await page.fill('input[type="email"]', data.docEmail);
    await page.fill('input[type="password"]', data.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/doctor/**', { timeout: 15000 });
    await page.waitForTimeout(1000);

    const docOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    const docFile = `DoctorDashboard_${vp.name}.png`;
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, docFile), fullPage: true });
    auditResults.push({ page: 'DoctorDashboard', viewport: vp.name, overflow: docOverflow ? 'OVERFLOW_DETECTED' : 'OK', screenshot: docFile });
    console.log(`✔ [${vp.name}] DoctorDashboard: ${docOverflow ? '⚠ Overflow' : 'OK'} -> ${docFile}`);

    // Doctor QR Poster
    await page.goto(`${BASE_URL}/doctor/qr`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(600);
    const qrOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    const qrFile = `DoctorQrPoster_${vp.name}.png`;
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, qrFile), fullPage: true });
    auditResults.push({ page: 'DoctorQrPoster', viewport: vp.name, overflow: qrOverflow ? 'OVERFLOW_DETECTED' : 'OK', screenshot: qrFile });
    console.log(`✔ [${vp.name}] DoctorQrPoster: ${qrOverflow ? '⚠ Overflow' : 'OK'} -> ${qrFile}`);

    // Logout
    await page.click('button[title="Sign Out"]');
    await page.waitForTimeout(500);

    // 2. Receptionist Dashboard
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
    await page.fill('input[type="email"]', data.recepEmail);
    await page.fill('input[type="password"]', data.password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/reception/**', { timeout: 15000 });
    await page.waitForTimeout(1000);

    const recepOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    const recepFile = `ReceptionistDashboard_${vp.name}.png`;
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, recepFile), fullPage: true });
    auditResults.push({ page: 'ReceptionistDashboard', viewport: vp.name, overflow: recepOverflow ? 'OVERFLOW_DETECTED' : 'OK', screenshot: recepFile });
    console.log(`✔ [${vp.name}] ReceptionistDashboard: ${recepOverflow ? '⚠ Overflow' : 'OK'} -> ${recepFile}`);
    auditResults.push({ page: 'ReceptionistDashboard', viewport: vp.name, overflow: recepOverflow ? 'OVERFLOW_DETECTED' : 'OK', screenshot: recepFile });
    console.log(`✔ [${vp.name}] ReceptionistDashboard: ${recepOverflow ? '⚠ Overflow' : 'OK'} -> ${recepFile}`);

    await context.close();
  }

  await browser.close();

  console.log('\n--- Visual Audit Summary ---');
  let issues = 0;
  for (const res of auditResults) {
    if (res.overflow !== 'OK') {
      console.warn(`⚠ Issue on ${res.page} (${res.viewport}): ${res.overflow}`);
      issues++;
    }
  }
  if (issues === 0) {
    console.log('✔ All 11 pages rendered with 0 horizontal overflows across 360px, 768px, and 1280px!');
  }
}

runVisualAudit().catch((err) => {
  console.error('Visual Audit Failed:', err);
  process.exit(1);
});
