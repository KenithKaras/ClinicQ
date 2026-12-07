# ClinicQ Emergency SOP: Paper & Offline Contingency Guide

> **Target Audience:** Clinic Owners, Doctors, and Reception Staff  
> **Scope:** Operational continuity during broadband outages, power failures, or cloud connectivity disruption.  
> **Golden Rule:** Patient care never stops. When technology disconnects, switch instantly to the physical register.

---

## 1. Immediate Action (Within 60 Seconds of Outage)

When ClinicQ displays the top orange banner:  
**`Offline — Reconnecting... Last updated: HH:MM`**

1. **Do Not Panic & Do Not Refresh Repeatedly**: The application maintains your last visible queue state in browser memory and retries automatically with exponential backoff.
2. **Announce to Waiting Room**: The receptionist or attendant verbally announces:  
   *"Our digital display is temporarily synchronizing. Tokens will continue in sequence without interruption."*
3. **Bring Out the Emergency Kit**:
   - Pre-numbered paper token slips (Pads numbered 1–100).
   - Physical Clinic Queue Register Binder & Pen.
   - Erasable tabletop whiteboard or chalkboard (if TV display loses power).

---

## 2. Emergency Paper Queue Register Format

Keep a dedicated physical ledger binder at the reception desk. Format each daily page as follows:

| Token # | Patient Full Name | Phone (Optional) | Arrival Time | Consultation Status | Bill (₹) | Paid Via | Catch-Up Synced? |
|:-------:|:------------------|:-----------------|:------------:|:-------------------:|:--------:|:--------:|:----------------:|
| 14      | Ramesh Kulkarni   | +91 98xxxxxx12   | 10:45 AM     | Done                | 500      | Cash     | [ ] Yes          |
| 15      | Sunita Patil      | +91 97xxxxxx44   | 10:52 AM     | Done                | 500      | UPI QR   | [ ] Yes          |
| 16      | Abdul Khan        | +91 99xxxxxx89   | 11:05 AM     | In Consultation     | —        | —        | [ ] Yes          |

> **Privacy Rule:** Always keep the ledger sheet covered with a clipboard cover sheet so waiting patients standing near the reception desk cannot view names or medical reasons.

---

## 3. Token Allocation During Outage

1. **Last Digital Token Identified**: Check the last token issued on your offline screen (e.g., Token #13).
2. **Issue Next Physical Token**: Issue physical slip **#14** from your pre-printed token pad to the next arriving patient.
3. **Physical Slip Details**:
   - Write Clinic Name & Date.
   - Large bold Token Number (e.g., **#14**).
   - Instruct patient: *"Please wait in the waiting lounge. We will announce your token number aloud."*

---

## 4. Consultation & Calling Patients

1. **Doctor-Receptionist Communication**:
   - If intercom/WiFi is down: The doctor rings the desk bell or the attendant notifies the doctor when the room is sanitized and ready.
2. **Verbal Announcements**:
   - Attendant calls: *"Token Number 14, Mr. Ramesh, please proceed to Consulting Room 1."*
   - Update the manual whiteboard in the waiting room: **Now Serving: #14**.
3. **Billing & Receipts**:
   - Doctor notes consultation fee on the prescription slip.
   - Receptionist collects payment and issues a handwritten paper receipt from the manual receipt book.
   - For UPI: Patients can scan the physical printed clinic UPI QR standee on the reception counter.

---

## 5. Catch-Up Reconciliation Protocol (When Connection Restores)

Once power or internet returns, the ClinicQ dashboard banner turns green:  
**`Connection Restored — Synced at HH:MM`**

1. **Do Not Overwrite Live Patients**: If new digital bookings arrived while reconnecting, check the dashboard first.
2. **Step-by-Step Catch-Up Entry**:
   - On the **Receptionist Dashboard**, click **"+ Walk-In"** for each offline patient in chronological order from your paper register.
   - Enter Patient Name and Phone Number.
   - In consultation status:
     - If patient has already completed their visit, mark **"Mark Done"**, enter the consultation fee, and click **"Mark Paid"** (Cash or UPI).
     - If patient is still waiting, leave them in **Waiting** status with their assigned token.
3. **Financial Ledger Balancing**:
   - Go to the **Financials & Reports** tab on the Doctor or Receptionist dashboard.
   - Compare the digital cash/UPI totals with your physical register and physical cash drawer.
   - Initial the **"Catch-Up Synced? [X] Yes"** checkbox on the physical register.
4. **Archive Register**: File the physical sheet into the monthly clinic audit binder.

---

## 6. Emergency Kit Checklist (Check Every Monday Morning)

- [ ] 2x Pre-printed token slip pads (numbered 1–100).
- [ ] 1x Physical spiral queue register notebook.
- [ ] 2x Black pens and 1x clipboard with privacy flap.
- [ ] 1x Dry-erase whiteboard marker and eraser.
- [ ] 1x Laminated Clinic Standee with static UPI QR code.
