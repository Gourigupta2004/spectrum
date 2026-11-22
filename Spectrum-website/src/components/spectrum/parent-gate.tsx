import { useEffect, useState, type FormEvent } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Lock, X } from "lucide-react";
import { ApiError, hasApi } from "@/lib/api";
import { verifyParent } from "@/lib/parent-access";
import { fill } from "@/lib/text";
import { useSite } from "@/lib/use-site";

/** What the form needs to know about the institution being opened. */
export type GateInstitution = {
  id: string;
  name: string;
  /** False when the institution has no parents' login yet: nobody can verify. */
  parentAccess?: boolean | undefined;
};

const inputClass =
  "w-full rounded-xl border border-border bg-background/60 px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-transparent focus:outline-none focus:ring-2 focus:ring-violet";

/**
 * The parents' username and password for one institution. On success the
 * pass is stored (lib/parent-access) and `onVerified` runs.
 */
export function ParentGateForm({
  institution,
  onVerified,
  onCancel,
}: {
  institution: GateInstitution;
  onVerified: () => void;
  onCancel?: (() => void) | undefined;
}) {
  const { copy } = useSite();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const vars = { institution: institution.name };
  const unavailable = institution.parentAccess === false;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await verifyParent(institution.id, username, password);
      setBusy(false);
      onVerified();
    } catch (err) {
      // A wrong login is the admin's wording; anything else (rate limit,
      // network) is the server's own message.
      const wrong = err instanceof ApiError && (err.status === 401 || err.status === 400);
      const notSetUp = err instanceof ApiError && err.status === 403;
      setError(
        notSetUp
          ? fill(copy.parentGateUnavailable, vars)
          : wrong || !(err instanceof Error) || !err.message
            ? fill(copy.parentGateError, vars)
            : err.message,
      );
      setBusy(false);
    }
  };

  return (
    <div>
      <span className="spectrum-fill grid h-11 w-11 place-items-center rounded-full">
        <Lock className="h-4 w-4" />
      </span>
      <p className="mt-5 font-display text-xs uppercase tracking-[0.24em] text-muted-foreground">
        {copy.parentGateEyebrow}
      </p>
      <h2 className="mt-2 font-display text-2xl text-foreground sm:text-3xl">
        {copy.parentGateTitle}
      </h2>
      <p className="mt-1 text-xs font-semibold uppercase tracking-[0.18em] text-teal">
        {institution.name}
      </p>

      {unavailable ? (
        <p className="mt-5 text-sm font-medium text-muted-foreground">
          {fill(copy.parentGateUnavailable, vars)}
        </p>
      ) : (
        <>
          <p className="mt-4 text-sm font-medium text-muted-foreground">
            {fill(copy.parentGateBody, vars)}
          </p>
          <form className="mt-6 space-y-4" onSubmit={submit}>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              required
              autoFocus
              placeholder={copy.parentGateUsername}
              aria-label={copy.parentGateUsername}
              className={inputClass}
            />
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
              placeholder={copy.parentGatePassword}
              aria-label={copy.parentGatePassword}
              className={inputClass}
            />
            <button
              type="submit"
              disabled={busy}
              className="spectrum-fill w-full rounded-xl py-3.5 text-sm font-semibold disabled:opacity-60"
            >
              {busy ? "Checking…" : copy.parentGateButton}
            </button>
          </form>
          {error && (
            <p role="alert" className="mt-4 text-center text-xs font-medium text-[#ff9b6a]">
              {error}
            </p>
          )}
          {!hasApi && (
            <p className="mt-4 text-center text-xs text-muted-foreground">
              Demo — any username and password verifies.
            </p>
          )}
        </>
      )}
      {onCancel && (
        <button
          type="button"
          onClick={onCancel}
          className="mt-4 w-full text-center text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
        >
          {copy.parentGateCancel}
        </button>
      )}
    </div>
  );
}

/** The form as a popup, e.g. from a blurred event card. */
export function ParentGateDialog({
  institution,
  onClose,
  onVerified,
}: {
  institution: GateInstitution | null;
  onClose: () => void;
  onVerified: () => void;
}) {
  const open = institution !== null;
  useEffect(() => {
    if (!open) return;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = "";
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {institution && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[80] grid place-items-center bg-black/70 p-4 backdrop-blur-md"
          onClick={onClose}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            initial={{ scale: 0.94, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.96, opacity: 0 }}
            transition={{ type: "spring", stiffness: 260, damping: 26 }}
            onClick={(e) => e.stopPropagation()}
            className="spectrum-border glass relative w-full max-w-md overflow-hidden rounded-3xl bg-surface p-7 sm:p-8"
          >
            <button
              onClick={onClose}
              aria-label="Close"
              className="absolute right-4 top-4 z-10 text-foreground/80 transition-colors hover:text-foreground"
            >
              <X className="h-5 w-5" />
            </button>
            <ParentGateForm institution={institution} onVerified={onVerified} />
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/** The form standing in for a page's content, e.g. a gallery opened by link. */
export function ParentGateCard({
  institution,
  onVerified,
  onCancel,
}: {
  institution: GateInstitution;
  onVerified: () => void;
  onCancel?: (() => void) | undefined;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 18, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 240, damping: 26 }}
      className="spectrum-border glass mx-auto mt-10 w-full max-w-md overflow-hidden rounded-3xl bg-surface p-7 sm:p-8"
    >
      <ParentGateForm institution={institution} onVerified={onVerified} onCancel={onCancel} />
    </motion.div>
  );
}
