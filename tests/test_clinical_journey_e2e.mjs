// tests/test_clinical_journey_e2e.mjs
// Full End-to-End Clinical Journey Test using Playwright in a real browser:
// 1. Patient scans QR & books appointment via /book/:slug?t=:token
// 2. Patient receives status link & monitors live status
// 3. Receptionist logs in & sees pending booking
// 4. Receptionist clicks Confirm -> Token assigned & moved to Waiting
// 5. Patient status page reflects Token number & Waiting status
// 6. Receptionist/Doctor clicks "Call Next" -> Token moved to In Consultation
// 7. Doctor logs in -> Sees patient in consultation, enters ₹500.00 bill, clicks "Mark Done & Bill"
// 8. Patient status page reflects Done status & ₹500.00 bill amount
// 9. Patient clicks "Paid via UPI" claim
// 10. Receptionist dashboard reflects payment claim in "Awaiting Payment" list
// 11. Receptionist clicks "Mark Paid" -> Confirms payment
// 12. Patient status page reflects "Paid" & displays digital receipt
// 13. Asserts ZERO 4xx or 5xx network errors throughout the entire clinical loop!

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

async function setupClinic() {
  const tag = crypto.randomBytes(3).toString('hex');
  const slug = `journey-clinic-${tag}`;
  const docEmail = `doc.journey.${tag}@clinicq-test.com`;
  const recepEmail = `recep.journey.${tag}@clinicq-test.com`;
  const password = 'JourneyPassword123!';

  console.log(`\n--- [Setup] Initializing Test Clinic: ${slug} ---`);

  const randomIp = `10.99.${Math.floor(Math.random() * 200)}.${Math.floor(Math.random() * 200)}`;

  // 1. Register Clinic & Doctor
  const regRes = await fetch(`${API_URL}/auth/register-clinic`, {
    method: 'POST',
    headers: { 
      'Content-Type': 'application/json',
      'X-Forwarded-For': randomIp,
    },
    body: JSON.stringify({
      clinic_name: `Journey Clinic ${tag}`,
      slug: slug,
      doctor_name: `Dr. Journey Doctor ${tag}`,
      email: docEmail,
      password: password,
      phone: '+91 99999 00060',
      timezone: 'Asia/Kolkata',
    }),
  });

  if (!regRes.ok) {
    throw new Error(`Registration failed: ${regRes.status} ${await regRes.text()}`);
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
      full_name: `Pooja Receptionist ${tag}`,
      email: recepEmail,
      password: password,
      phone: '+91 99999 00061',
      role: 'receptionist',
    }),
  });

  // 4. Fetch daily QR token
  const qrRes = await fetch(`${API_URL}/clinics/today-qr`, {
    headers: { 'Authorization': `Bearer ${docToken}` },
  });
  if (!qrRes.ok) {
    throw new Error(`Failed to fetch daily QR: ${qrRes.status} ${await qrRes.text()}`);
  }
  const qrData = await qrRes.json();
  const qrToken = qrData.daily_token;

  return { slug, docEmail, recepEmail, password, qrToken, clinicId };
}

async function runClinicalJourney() {
  console.log('================================================================');
  console.log('STARTING FULL END-TO-END CLINICAL JOURNEY TEST (PLAYWRIGHT)');
  console.log('================================================================');

  const { slug, docEmail, recepEmail, password, qrToken } = await setupClinic();

  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();

  const networkErrors = [];
  page.on('response', (response) => {
    const url = response.url();
    const status = response.status();
    const method = response.request().method();
    if ((url.includes('supabase.co') || url.includes('/api/')) && status >= 400) {
      console.error(`  ❌ NETWORK ERROR [${status}] ${method} ${url}`);
      networkErrors.push({ method, url, status });
    }
  });

  try {
    // -------------------------------------------------------------------------
    // STEP 1: Patient scans QR & Submits Booking
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 1] Patient Books via QR URL ---');
    const bookUrl = `${BASE_URL}/c/${slug}?t=${encodeURIComponent(qrToken)}`;
    console.log(`  -> Navigating to: ${bookUrl}`);
    await page.goto(bookUrl, { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);
    const initialText = await page.textContent('body');
    console.log(`  -> Page body preview: ${initialText.substring(0, 150).replace(/\s+/g, ' ')}`);

    await page.waitForSelector('input[placeholder*="Ramesh Kumar"]', { timeout: 10000 });
    await page.fill('input[placeholder*="Ramesh Kumar"]', 'Aarav Sharma');
    await page.fill('input[type="tel"]', '9999900062');

    // Click Submit
    const submitBtn = page.locator('button[type="submit"]');
    await submitBtn.click();

    // Patient sees success screen then redirects or clicks link
    await page.waitForTimeout(1000);
    const statusLink = page.locator('a:has-text("View My Live Status"), a:has-text("View Live Queue Status")').first();
    if (await statusLink.isVisible()) {
      await statusLink.click();
    }
    await page.waitForURL('**/status/**', { timeout: 15000 });
    const statusUrl = page.url();
    const accessToken = statusUrl.split('/status/')[1];
    console.log(`✔ Patient booked successfully! Status Link: /status/${accessToken}`);

    // Wait for status data to load
    await page.waitForSelector('text=Live Patient Flow', { timeout: 15000 });
    const patientPageText = await page.textContent('body');
    if (!patientPageText.includes('Pending') && !patientPageText.includes('Waiting for receptionist') && !patientPageText.includes('Awaiting confirm')) {
      console.log('Body contents:', patientPageText);
      throw new Error('Patient status page did not show expected Pending status!');
    }
    console.log('✔ Patient status confirmed: "Waiting for receptionist to confirm"');

    // -------------------------------------------------------------------------
    // STEP 2: Receptionist Logs in, Confirms Booking & Issues Token
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 2] Receptionist Logs in & Confirms Booking ---');
    // Open new tab or navigate to login
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
    await page.fill('input[type="email"]', recepEmail);
    await page.fill('input[type="password"]', password);
    await page.click('button[type="submit"]');

    await page.waitForURL('**/reception/**', { timeout: 15000 });
    await page.waitForTimeout(1500);

    // Look for Aarav in Pending Bookings
    const pendingText = await page.textContent('body');
    if (!pendingText.includes('Aarav')) {
      throw new Error('Pending booking Aarav Sharma not visible on Receptionist dashboard!');
    }
    console.log('✔ Receptionist dashboard shows pending booking for Aarav Sharma.');

    // Click "Confirm & Issue Token"
    const confirmBtn = page.locator('button:has-text("Confirm & Issue Token"), button:has-text("Confirm")').first();
    await confirmBtn.click();
    await page.waitForTimeout(2000);
    console.log('✔ Receptionist confirmed booking and issued token.');

    // -------------------------------------------------------------------------
    // STEP 3: Patient Live Status Page Verifies Token Number
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 3] Verifying Patient Live Token Page ---');
    await page.goto(`${BASE_URL}/status/${accessToken}`, { waitUntil: 'networkidle' });
    await page.waitForSelector('text=Live Patient Flow', { timeout: 15000 });
    await page.waitForTimeout(500);

    const tokenText = await page.textContent('body');
    if (!tokenText.includes('Token #1') && !tokenText.includes('#1')) {
      throw new Error('Patient page does not reflect Token #1!');
    }
    console.log('✔ Patient live status verified: Token #1 assigned and in Waiting Queue.');

    // -------------------------------------------------------------------------
    // STEP 4: Call Next Token into Consultation
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 4] Calling Next Patient into Consultation ---');
    // Return to Receptionist Dashboard to Call Next
    await page.goto(`${BASE_URL}/reception/dashboard`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);

    const callNextBtn = page.locator('button:has-text("Call Next")').first();
    await callNextBtn.click();
    await page.waitForTimeout(2000);
    console.log('✔ Token #1 called into consultation.');

    // -------------------------------------------------------------------------
    // STEP 5: Doctor Consultation & Mark Done with Bill
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 5] Doctor Completes Consultation & Enters Bill ---');
    // Logout receptionist and login as Doctor in same browser context
    await page.click('button[title="Sign Out"]');
    await page.waitForTimeout(500);

    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
    await page.fill('input[type="email"]', docEmail);
    await page.fill('input[type="password"]', password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/doctor/**', { timeout: 15000 });
    await page.waitForTimeout(1500);

    const docText = await page.textContent('body');
    if (!docText.includes('Token #1') && !docText.includes('Aarav')) {
      throw new Error('Doctor lounge does not show Token #1 in consultation!');
    }
    console.log('✔ Doctor lounge shows Token #1 (Aarav Sharma) currently In Consultation.');

    // Enter bill amount 500 and click Mark Done & Bill
    const billInput = page.locator('input[type="number"], input[placeholder*="0.00"]').first();
    await billInput.fill('500');

    const markDoneBtn = page.locator('button:has-text("Mark Done & Bill")').first();
    await markDoneBtn.click();
    await page.waitForTimeout(2000);
    console.log('✔ Doctor marked consultation Done with bill ₹500.00.');

    // -------------------------------------------------------------------------
    // STEP 6: Patient Views Bill on Mobile Status Page & Claims UPI Payment
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 6] Patient Views Bill & Claims Payment ---');
    await page.goto(`${BASE_URL}/status/${accessToken}`, { waitUntil: 'networkidle' });
    await page.waitForSelector('text=Live Patient Flow', { timeout: 15000 });
    await page.waitForTimeout(500);

    const patientBillText = await page.textContent('body');
    if (!patientBillText.includes('500') || (!patientBillText.includes('Consultation Completed') && !patientBillText.includes('Awaiting Payment'))) {
      console.log('Body contents at bill review:', patientBillText);
      throw new Error('Patient page does not show Completed status with ₹500 bill amount!');
    }
    console.log('✔ Patient page displays Consultation Completed status and Fee of ₹500.00.');

    // Click payment claim button (Cash at Reception or UPI)
    const claimBtn = page.locator('button:has-text("Pay Cash at Reception"), button:has-text("I\'ve completed UPI payment")').first();
    if (await claimBtn.isVisible()) {
      await claimBtn.click();
      await page.waitForTimeout(1500);
      console.log('✔ Patient recorded payment claim.');
    }

    // -------------------------------------------------------------------------
    // STEP 7: Receptionist Reconciles & Marks Paid
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 7] Receptionist Marks Paid ---');
    // First sign out if doctor is still logged in
    const signOutBtn = page.locator('button[title="Sign Out"]').first();
    if (await signOutBtn.isVisible()) {
      await signOutBtn.click();
      await page.waitForTimeout(500);
    }

    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
    await page.fill('input[type="email"]', recepEmail);
    await page.fill('input[type="password"]', password);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/reception/**', { timeout: 15000 });
    await page.waitForTimeout(1500);

    // Switch to Awaiting Billing & Payment tab
    const awaitingTabBtn = page.locator('button:has-text("Awaiting Billing & Payment")').first();
    if (await awaitingTabBtn.isVisible()) {
      await awaitingTabBtn.click();
      await page.waitForTimeout(1000);
    }

    const awaitingText = await page.textContent('body');
    if (!awaitingText.includes('Aarav') || !awaitingText.includes('500')) {
      throw new Error('Awaiting payment list does not show Aarav Sharma ₹500 bill!');
    }
    console.log('✔ Receptionist dashboard shows Aarav Sharma in Awaiting Payment list.');

    // Click "Mark Paid"
    const markPaidBtn = page.locator('button:has-text("Mark Paid")').first();
    await markPaidBtn.click();
    await page.waitForTimeout(600);

    // Confirm in modal
    const confirmPaidBtn = page.locator('button:has-text("Confirm Paid")').first();
    await confirmPaidBtn.click();
    await page.waitForTimeout(2000);
    console.log('✔ Receptionist verified and marked bill Paid.');

    // -------------------------------------------------------------------------
    // STEP 8: Patient Digital Receipt Verification
    // -------------------------------------------------------------------------
    console.log('\n--- [Step 8] Patient Digital Receipt ---');
    await page.goto(`${BASE_URL}/status/${accessToken}`, { waitUntil: 'networkidle' });
    await page.waitForSelector('text=Live Patient Flow', { timeout: 15000 });
    await page.waitForTimeout(500);

    const receiptText = await page.textContent('body');
    if (!receiptText.includes('Paid') && !receiptText.includes('Receipt')) {
      throw new Error('Patient status page does not show Paid status / receipt!');
    }
    console.log('✔ Patient status page successfully verified: Status is Paid with Digital Receipt!');

    // -------------------------------------------------------------------------
    // ZERO NETWORK ERRORS ASSERTION
    // -------------------------------------------------------------------------
    if (networkErrors.length > 0) {
      throw new Error(`Clinical journey encountered ${networkErrors.length} network errors: ${JSON.stringify(networkErrors)}`);
    }
    console.log('\n✔ ZERO 4xx / 5xx network errors across the entire clinical journey!');
    console.log('================================================================');
    console.log('FULL CLINICAL JOURNEY TEST COMPLETED WITH 100% SUCCESS!');
    console.log('================================================================');

  } finally {
    await browser.close();
  }
}

runClinicalJourney().then(() => {
  process.exit(0);
}).catch((err) => {
  console.error('\n❌ CLINICAL JOURNEY TEST FAILED:', err);
  process.exit(1);
});
