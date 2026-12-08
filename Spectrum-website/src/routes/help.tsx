import { createFileRoute } from "@tanstack/react-router";
import { Fragment, useEffect, useState, type CSSProperties } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  AlertTriangle,
  ArrowUpRight,
  Download,
  Info,
  LifeBuoy,
  ShieldAlert,
  X,
  ZoomIn,
} from "lucide-react";
import { Orb } from "@/components/spectrum/orb";
import { getHelp, partId, type GuideNote, type GuidePart, type GuideStep } from "@/lib/help-guide";

export const Route = createFileRoute("/help")({
  loader: () => getHelp(),
  staleTime: 60_000,
  head: () => ({
    meta: [
      { title: "Help — User Guide for Institutions | Spectrum" },
      {
        name: "description",
        content:
          "A clear step by step guide to the Spectrum institution portal: logging in, class photographs, individual photographs and final approval.",
      },
    ],
  }),
  component: HelpPage,
});

/** One colour of the Spectrum palette per part, in turn, so a reader always knows where they are. */
const ACCENTS = [
  "var(--sp-violet)",
  "var(--sp-orange)",
  "var(--sp-teal)",
  "#D6339A",
  "var(--sp-yellow)",
];

const accent = (index: number) =>
  ({ "--accent": ACCENTS[index % ACCENTS.length] }) as CSSProperties;

const eyebrow = "font-display text-[0.7rem] font-semibold uppercase tracking-[0.24em]";

const ADDRESS = /\b((?:https?:\/\/)?(?:[a-z0-9-]+\.)+(?:in|com|org|net)\b)/gi;

/** The guide's wording, with any web address in it (spectrumphotographics.in) made a link. */
function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split(ADDRESS).map((part, i) =>
        i % 2 === 0 ? (
          <Fragment key={i}>{part}</Fragment>
        ) : (
          <a
            key={i}
            href={/^https?:/i.test(part) ? part : `https://${part}`}
            className="font-semibold text-teal underline decoration-teal/40 underline-offset-4 transition-colors hover:text-foreground"
          >
            {part}
          </a>
        ),
      )}
    </>
  );
}

/**
 * The User Guide for Institutions, as a page. The guide is a PDF the team
 * uploads in the admin; the page shows what was read from it, in the guide's
 * order — cover, how to use it, then each part with its numbered steps. A
 * screenshot opens larger when tapped.
 */
function HelpPage() {
  const { guide, pdf } = Route.useLoaderData();
  const { cover, howTo, parts, help } = guide;
  const [zoom, setZoom] = useState<GuideStep | null>(null);
  // The second half of the title takes the gradient: "USER GUIDE [FOR INSTITUTIONS]".
  const words = cover.title.split(" ");
  const half = Math.ceil(words.length / 2);

  return (
    <div className="grain relative min-h-screen overflow-x-clip pb-24 pt-28">
      <Orb
        className="left-[-12%] top-20"
        colors={["#8b5cf6", "#D6339A"]}
        size={560}
        opacity={0.1}
      />
      <Orb
        className="right-[-14%] top-[38rem]"
        colors={["#2fbf8f", "#3f6fa1"]}
        size={520}
        opacity={0.08}
        delay={6}
      />

      <div className="relative z-10 mx-auto max-w-5xl px-6">
        {/* Cover */}
        <header className="pt-6 text-center md:pt-12">
          <motion.p
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className={`${eyebrow} text-violet`}
          >
            {cover.title}
          </motion.p>
          <span className="spectrum-hairline mx-auto mt-4 block w-24" />
          <motion.h1
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.05 }}
            className="mt-8 font-display text-4xl font-semibold leading-tight text-foreground md:text-6xl"
          >
            {words.slice(0, half).join(" ")}{" "}
            <span className="spectrum-text">{words.slice(half).join(" ")}</span>
          </motion.h1>
          {cover.subtitle && (
            <p className="mt-5 font-display text-xl font-semibold text-violet md:text-2xl">
              {cover.subtitle}
            </p>
          )}
          {cover.sections.length > 0 && (
            <p className="mt-5 flex flex-wrap items-center justify-center gap-x-3 gap-y-2 text-xs font-semibold uppercase tracking-[0.18em] text-foreground">
              {cover.sections.map((s, i) => (
                <Fragment key={s}>
                  {i > 0 && <span aria-hidden className="spectrum-fill h-1 w-1 rounded-full" />}
                  <span>{s}</span>
                </Fragment>
              ))}
            </p>
          )}
          {cover.warnings.length > 0 && (
            <div className="mt-10">
              <div className="inline-flex max-w-full items-start gap-3 rounded-2xl border border-[#e8503a]/50 bg-[#e8503a]/10 px-5 py-3.5 text-left">
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-[#ff9b6a]" />
                <p className="text-sm font-semibold leading-relaxed text-[#ff9b6a]">
                  {cover.warnings.map((w) => (
                    <span key={w} className="block">
                      {w}
                    </span>
                  ))}
                </p>
              </div>
            </div>
          )}
          {pdf && (
            <a
              href={pdf}
              target="_blank"
              rel="noreferrer"
              className="mt-8 inline-flex min-h-11 items-center gap-2 rounded-full border border-border bg-surface/70 px-5 text-sm font-semibold text-foreground transition-colors hover:border-teal hover:text-teal"
            >
              <Download className="h-4 w-4" /> Download as PDF
            </a>
          )}
        </header>

        {/* How to use this guide */}
        <section className="mt-20 md:mt-28">
          {howTo.title && (
            <h2 className="font-display text-2xl font-semibold text-foreground md:text-3xl">
              {howTo.title}
            </h2>
          )}
          <div className="mt-8 space-y-4">
            {parts.map((part, index) => (
              <Fragment key={part.letter}>
                {howTo.nextStage && howTo.nextStage.before === part.letter && (
                  <div className="rounded-2xl border border-border border-l-2 border-l-teal bg-surface/70 px-5 py-4">
                    <p className={`${eyebrow} text-violet`}>{howTo.nextStage.title}</p>
                    {howTo.nextStage.text.map((t) => (
                      <p key={t} className="mt-2 text-sm leading-relaxed text-muted-foreground">
                        {t}
                      </p>
                    ))}
                  </div>
                )}
                <a
                  href={`#${partId(part)}`}
                  style={accent(index)}
                  className="group grid gap-x-6 gap-y-1.5 rounded-2xl border border-border bg-surface/70 px-5 py-4 transition-colors hover:border-[var(--accent)] md:grid-cols-[22rem_1fr_auto] md:items-center"
                >
                  <span className="font-display text-sm font-semibold uppercase tracking-[0.12em] text-[var(--accent)]">
                    PART {part.letter} — {part.shortTitle}
                  </span>
                  <span className="text-sm font-medium text-foreground">
                    <span className="font-semibold text-[#ff9b6a]">{part.range}</span>
                    <span aria-hidden className="mx-2 text-muted-foreground">
                      |
                    </span>
                    {part.summary}
                  </span>
                  <ArrowUpRight className="hidden h-4 w-4 text-muted-foreground transition-all group-hover:translate-x-0.5 group-hover:text-[var(--accent)] md:block" />
                </a>
              </Fragment>
            ))}
          </div>
          {howTo.closing && (
            <p className="mt-6 text-sm font-semibold text-foreground">{howTo.closing}</p>
          )}
        </section>

        {parts.map((part, index) => (
          <Part key={part.letter} part={part} index={index} onZoom={setZoom} />
        ))}

        {/* The guide's closing page: "Still need assistance ?" */}
        {help.title && (
          <section className="spectrum-border glass mt-24 rounded-3xl bg-surface px-6 py-12 text-center md:px-12">
            <span className="spectrum-fill inline-grid h-12 w-12 place-items-center rounded-full">
              <LifeBuoy className="h-5 w-5" />
            </span>
            <h2 className="mt-5 font-display text-3xl font-semibold text-violet md:text-4xl">
              {help.title}
            </h2>
            <p className="mx-auto mt-4 max-w-2xl text-base font-medium leading-relaxed text-muted-foreground">
              {help.text}
            </p>
          </section>
        )}
      </div>

      <Lightbox step={zoom} onClose={() => setZoom(null)} />
    </div>
  );
}

function Part({
  part,
  index,
  onZoom,
}: {
  part: GuidePart;
  index: number;
  onZoom: (step: GuideStep) => void;
}) {
  return (
    <section id={partId(part)} style={accent(index)} className="scroll-mt-28 pt-24 md:pt-32">
      {/* The part's opening page */}
      <div className="text-center">
        <p className={`${eyebrow} text-[var(--accent)]`}>PART {part.letter}</p>
        <h2 className="mt-3 font-display text-3xl font-semibold leading-tight text-foreground md:text-5xl">
          {part.title}
        </h2>
        <span className="spectrum-hairline mx-auto mt-6 block w-full max-w-md" />
        <p className="mt-4 text-sm font-semibold text-[#ff9b6a]">{part.range}</p>
        {part.intro && (
          <p className="mx-auto mt-6 max-w-2xl text-base font-medium leading-relaxed text-muted-foreground">
            {part.intro}
          </p>
        )}
      </div>

      {part.aside && (
        <div className="mx-auto mt-8 max-w-3xl rounded-2xl border border-border border-l-2 border-l-teal bg-surface/70 px-5 py-4">
          <p className={`${eyebrow} text-violet`}>{part.aside.title}</p>
          <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{part.aside.text}</p>
        </div>
      )}

      <ol className="mx-auto mt-8 grid max-w-3xl gap-2 sm:grid-cols-2">
        {part.steps.map((step) => (
          <li key={step.number}>
            <a
              href={`#step-${step.number}`}
              className="group flex items-baseline gap-3 rounded-xl border border-border bg-surface/60 px-4 py-2.5 text-sm font-medium text-foreground transition-colors hover:border-[var(--accent)]"
            >
              <span className="font-display text-sm font-semibold text-[var(--accent)]">
                {step.number}
              </span>
              <span>{step.listed}</span>
            </a>
          </li>
        ))}
      </ol>

      <div className="mt-14 space-y-10">
        {part.steps.map((step) => (
          <Step key={step.number} part={part} step={step} onZoom={onZoom} />
        ))}
      </div>
    </section>
  );
}

function Step({
  part,
  step,
  onZoom,
}: {
  part: GuidePart;
  step: GuideStep;
  onZoom: (step: GuideStep) => void;
}) {
  return (
    <motion.article
      id={`step-${step.number}`}
      initial={{ opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-80px" }}
      transition={{ duration: 0.5, ease: [0.4, 0, 0.2, 1] }}
      className="spectrum-border glass scroll-mt-28 rounded-3xl bg-surface p-6 md:p-10"
    >
      <p className={`${eyebrow} text-[var(--accent)]`}>
        PART {part.letter} — {part.title}
      </p>
      <h3 className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 font-display text-2xl font-semibold leading-tight text-foreground md:text-3xl">
        <span className="spectrum-text whitespace-nowrap">STEP {step.number}</span>
        <span aria-hidden className="hidden h-7 w-px bg-border sm:block" />
        <span>{step.title}</span>
      </h3>

      <ul className="mt-6 space-y-3">
        {step.points.map((point) => (
          <li key={point} className="flex gap-3.5">
            {/* Centred on the first line (leading-relaxed at 15px). */}
            <span
              aria-hidden
              className="mt-[0.5625rem] h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent)]"
            />
            <span className="text-[0.9375rem] leading-relaxed text-muted-foreground">
              <Rich text={point} />
            </span>
          </li>
        ))}
      </ul>

      {step.note && <Note note={step.note} />}

      {step.image && (
        <button
          type="button"
          onClick={() => onZoom(step)}
          aria-label={`Enlarge the screenshot for step ${step.number}`}
          className="group relative mt-8 block w-full overflow-hidden rounded-2xl border border-border bg-[#1C1A22] focus:outline-none focus:ring-2 focus:ring-violet"
        >
          <img
            src={step.image}
            alt={`Step ${step.number}: ${step.title}`}
            width={step.width}
            height={step.height}
            loading="lazy"
            decoding="async"
            draggable={false}
            className="h-auto w-full transition-transform duration-500 group-hover:scale-[1.015]"
          />
          <span className="pointer-events-none absolute bottom-3 right-3 inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-black/55 px-3 py-1.5 text-xs font-semibold text-white opacity-0 backdrop-blur-md transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
            <ZoomIn className="h-3.5 w-3.5" /> Enlarge
          </span>
        </button>
      )}
    </motion.article>
  );
}

function Note({ note }: { note: GuideNote }) {
  const caution = /caution|warning/i.test(note.kind);
  const Icon = caution ? AlertTriangle : Info;
  return (
    <div
      className={`mt-6 flex gap-3 rounded-2xl border px-4 py-3.5 ${
        caution ? "border-[#e8503a]/50 bg-[#e8503a]/10" : "border-violet/40 bg-violet/10"
      }`}
    >
      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${caution ? "text-[#ff9b6a]" : "text-violet"}`} />
      <p className="text-sm font-semibold leading-relaxed text-foreground">
        <span className={`tracking-[0.08em] ${caution ? "text-[#ff9b6a]" : "text-violet"}`}>
          {note.kind}
        </span>
        <span aria-hidden className="mx-2 text-muted-foreground">
          •
        </span>
        {note.text}
      </p>
    </div>
  );
}

/** A screenshot at the full width of the window; closes from the cross, the backdrop or Escape. */
function Lightbox({ step, onClose }: { step: GuideStep | null; onClose: () => void }) {
  useEffect(() => {
    if (!step) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, onClose]);

  return (
    <AnimatePresence>
      {step && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-label={`Step ${step.number}: ${step.title}`}
          className="fixed inset-0 z-[90] grid place-items-center bg-black/85 p-3 backdrop-blur-md md:p-8"
        >
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="absolute right-4 top-4 z-10 grid h-10 w-10 place-items-center rounded-full bg-black/50 text-white/85 backdrop-blur-md transition-colors hover:text-white focus:outline-none focus:ring-2 focus:ring-violet"
          >
            <X className="h-5 w-5" />
          </button>
          <motion.img
            initial={{ scale: 0.96, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.97, opacity: 0 }}
            transition={{ type: "spring", stiffness: 260, damping: 26 }}
            src={step.image}
            alt={`Step ${step.number}: ${step.title}`}
            width={step.width}
            height={step.height}
            onClick={(e) => e.stopPropagation()}
            className="max-h-[90svh] w-auto max-w-full rounded-2xl border border-white/15 object-contain shadow-2xl"
          />
        </motion.div>
      )}
    </AnimatePresence>
  );
}
