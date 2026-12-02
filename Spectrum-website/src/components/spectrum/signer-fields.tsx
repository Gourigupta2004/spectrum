import { emailOk, type Signer } from "@/lib/portal-signer";

const labelClass =
  "font-display text-[0.72rem] sm:text-[0.68rem] uppercase tracking-[0.2em] text-muted-foreground";
const inputClass =
  "mt-2 w-full rounded-xl border border-border bg-background/60 px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-transparent focus:outline-none focus:ring-2 focus:ring-violet";

/**
 * Name, mobile number and email of whoever is submitting — all required. The
 * email receives the record of what they lock. Never filled in for them, not
 * even by the browser: each submit is typed by the person making it.
 */
export function SignerFields({
  id,
  value,
  onChange,
  nameLabel,
  columns = 2,
}: {
  id: string;
  value: Signer;
  onChange: (next: Signer) => void;
  /** e.g. "Title written by", "Approved by", "Submitted by". */
  nameLabel: string;
  /** 3 lays the fields out in one row from tablet up. */
  columns?: 2 | 3;
}) {
  const set = (key: keyof Signer) => (e: React.ChangeEvent<HTMLInputElement>) =>
    onChange({ ...value, [key]: e.target.value });
  const badEmail = value.email.trim().length > 3 && !emailOk(value);
  const star = <span className="text-[#ff9b6a]">*</span>;

  return (
    <div>
      <div className={`grid gap-4 ${columns === 3 ? "sm:grid-cols-3" : "sm:grid-cols-2"}`}>
        <div>
          <label htmlFor={`${id}-name`} className={labelClass}>
            {nameLabel} {star}
          </label>
          <input
            id={`${id}-name`}
            value={value.name}
            onChange={set("name")}
            autoComplete="off"
            placeholder="Your full name"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor={`${id}-phone`} className={labelClass}>
            Mobile number {star}
          </label>
          <input
            id={`${id}-phone`}
            type="tel"
            inputMode="tel"
            autoComplete="off"
            value={value.phone}
            onChange={set("phone")}
            placeholder="Your mobile number"
            className={inputClass}
          />
        </div>
        <div className={columns === 2 ? "sm:col-span-2" : ""}>
          <label htmlFor={`${id}-email`} className={labelClass}>
            Email {star}
          </label>
          <input
            id={`${id}-email`}
            type="email"
            inputMode="email"
            autoComplete="off"
            value={value.email}
            onChange={set("email")}
            placeholder="Your email address"
            aria-invalid={badEmail}
            className={inputClass}
          />
        </div>
      </div>
      <p className={`mt-2 text-xs ${badEmail ? "text-[#ff9b6a]" : "text-muted-foreground"}`}>
        {badEmail
          ? "Please check the email address."
          : "We email you a copy of exactly what you submit; Spectrum keeps the same record."}
      </p>
    </div>
  );
}
