/**
 * Who is locking something on the portal: full name, mobile number and email.
 * Every Submit asks for all three; the email gets a record (a PDF) of exactly
 * what was locked, and Spectrum keeps the same record. Nothing is remembered:
 * each photo, class or card starts with empty fields, so whoever acts on it
 * types their own details every time.
 */
export type Signer = { name: string; phone: string; email: string };

const KEY = "spectrum.portal.signer"; // no longer written
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const emptySigner: Signer = { name: "", phone: "", email: "" };

// Earlier versions kept the last details in this browser; clear what they left.
if (typeof window !== "undefined") {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    /* storage unavailable: nothing was kept */
  }
}

export const nameOk = (s: Signer) => s.name.trim().length > 1;
export const phoneOk = (s: Signer) => s.phone.replace(/\D/g, "").length >= 7;
export const emailOk = (s: Signer) => EMAIL.test(s.email.trim());
export const signerReady = (s: Signer) => nameOk(s) && phoneOk(s) && emailOk(s);
