import React from 'react';

interface PrintableTokenSlipProps {
  clinicName: string;
  tokenNumber: number;
  appointmentDate: string;
  clinicTimezone?: string;
  onClose: () => void;
}

export const PrintableTokenSlip: React.FC<PrintableTokenSlipProps> = ({
  clinicName,
  tokenNumber,
  appointmentDate,
  clinicTimezone = 'Asia/Kolkata',
  onClose,
}) => {
  const handlePrint = () => {
    window.print();
  };

  // Format date and time in clinic's timezone
  let formattedDateTime = '';
  try {
    const now = new Date();
    formattedDateTime = new Intl.DateTimeFormat('en-IN', {
      timeZone: clinicTimezone,
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(now);
  } catch (e) {
    formattedDateTime = `${appointmentDate} ${new Date().toLocaleTimeString()}`;
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="slip-preview-title"
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in"
    >
      <div className="bg-white rounded-2xl max-w-sm w-full p-6 shadow-2xl border border-slate-200 text-center flex flex-col items-center">
        <h3 id="slip-preview-title" className="text-base font-bold text-slate-700 mb-4 print:hidden">
          Token Slip Preview (80mm Thermal / A4)
        </h3>

        {/* --- Actual Printable Area (80mm / 300px thermal slip) --- */}
        <div
          id="printable-slip"
          className="w-[280px] sm:w-[300px] border-2 border-dashed border-slate-300 rounded-xl p-5 bg-slate-50 text-slate-900 shadow-inner print:border-none print:shadow-none print:p-0 print:w-full print:bg-white"
        >
          <div className="border-b border-slate-300 pb-3 mb-3">
            <h2 className="text-lg font-black tracking-tight text-slate-900 uppercase">
              {clinicName}
            </h2>
            <p className="text-xs text-slate-600 mt-0.5">Clinic Queue Slip</p>
          </div>

          <div className="my-4">
            <span className="text-xs uppercase font-bold text-slate-500 tracking-wider">Your Token Number</span>
            <div className="text-6xl font-black text-teal-700 tracking-tight my-2 tabular-nums">
              #{tokenNumber}
            </div>
          </div>

          <div className="border-t border-slate-300 pt-3 mt-3 text-xs text-slate-600 space-y-1">
            <p className="font-semibold text-slate-700">{formattedDateTime}</p>
            <p className="font-medium text-teal-800 text-sm mt-2">
              Please wait to be called
            </p>
          </div>
        </div>

        {/* Print Stylesheet */}
        <style dangerouslySetInnerHTML={{ __html: `
          @media print {
            body * {
              visibility: hidden;
            }
            #printable-slip, #printable-slip * {
              visibility: visible;
            }
            #printable-slip {
              position: fixed;
              left: 0;
              top: 0;
              width: 80mm;
              margin: 0;
              padding: 4mm;
              font-family: sans-serif;
              text-align: center;
              border: none !important;
            }
          }
        ` }} />

        {/* Action Buttons */}
        <div className="flex gap-3 w-full mt-6 print:hidden">
          <button
            onClick={handlePrint}
            className="flex-1 bg-teal-600 hover:bg-teal-700 active:bg-teal-800 text-white font-semibold py-3 px-4 rounded-xl shadow-md transition min-h-[44px] flex items-center justify-center gap-2"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
            </svg>
            Print Slip
          </button>
          <button
            onClick={onClose}
            className="bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold py-3 px-4 rounded-xl transition min-h-[44px] flex items-center justify-center"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
