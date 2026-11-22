/**
 * Who is locking something on the portal: full name, mobile number and email.
 * Every Submit asks for all three; the email gets a record (a PDF) of exactly
 * what was locked, and Spectrum keeps the same record. The last details used
 * are remembered in this browser so a teacher titling many photos types them
 * once.
 */
export type Signer = { name: string; phone: string; email: string };

const KEY = "spectrum.portal.signer";
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const emptySigner: Signer = { name: "", phone: "", email: "" };

export function rememberedSigner(): Signer {
  if (typeof window === "undefined") return emptySigner;
  try {
    const saved = JSON.parse(window.localStorage.getItem(KEY) || "null") as Partial<Signer> | null;
    return { ...emptySigner, ...saved };
  } catch {
    return emptySigner;
  }
}

export function rememberSigner(signer: Signer) {
  try {
    window.localStorage.setItem(
      KEY,
      JSON.stringify({
        name: signer.name.trim(),
        phone: signer.phone.trim(),
        email: signer.email.trim(),
      }),
    );
  } catch {
    /* storage unavailable: they type it next time */
  }
}

export const nameOk = (s: Signer) => s.name.trim().length > 1;
export const phoneOk = (s: Signer) => s.phone.replace(/\D/g, "").length >= 7;
export const emailOk = (s: Signer) => EMAIL.test(s.email.trim());
export const signerReady = (s: Signer) => nameOk(s) && phoneOk(s) && emailOk(s);
