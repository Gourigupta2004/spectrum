import { Link } from "@tanstack/react-router";
import { motion } from "motion/react";
import { Lock } from "lucide-react";
import type { ReactNode } from "react";
import { hasApi } from "@/lib/api";
import type { SpectrumEvent } from "@/lib/spectrum-data";
import { useSite } from "@/lib/use-site";

/**
 * One event. Until the parent has verified for the event's institution the
 * card is `locked`: its cover is blurred (the backend only ever sends a
 * blurred one to the public; the demo blurs in CSS) and a click asks for the
 * institution's login instead of opening the gallery. Once verified, `image`
 * is the sharp cover fetched with the parent's pass.
 */
export function EventCard({
  event,
  index = 0,
  photosLabel = "photos",
  pricePrefix = "From ₹",
  locked = false,
  image,
  onLockedClick,
}: {
  event: SpectrumEvent;
  index?: number;
  photosLabel?: string;
  pricePrefix?: string;
  locked?: boolean;
  /** The sharp cover, for a verified parent; the event's own (blurred) one otherwise. */
  image?: string | undefined;
  onLockedClick?: ((event: SpectrumEvent) => void) | undefined;
}) {
  const { copy } = useSite();
  const src = (!locked && image) || event.image;
  const cardClass =
    "spectrum-border group relative block aspect-[3/4] w-full overflow-hidden rounded-2xl text-left transition-transform duration-500 hover:-translate-y-1.5";

  const body: ReactNode = (
    <>
      {src && (
        <img
          src={src}
          alt={locked ? "" : event.name}
          loading="lazy"
          draggable={false}
          className={`absolute inset-0 h-full w-full object-cover transition-transform duration-700 group-hover:scale-105 ${
            locked && !hasApi ? "scale-110 blur-[14px]" : ""
          }`}
        />
      )}
      <div className="absolute inset-0 bg-gradient-to-t from-[#1C1A22] via-[#1C1A22]/40 to-transparent" />
      {locked && (
        <span className="glass spectrum-border absolute left-1/2 top-[38%] z-[2] inline-flex -translate-x-1/2 -translate-y-1/2 items-center gap-2 whitespace-nowrap rounded-full px-4 py-2 text-xs font-semibold text-foreground">
          <Lock className="h-3.5 w-3.5" />
          {copy.parentGateLockedLabel}
        </span>
      )}
      <div className="absolute inset-x-0 bottom-0 z-[2] p-5">
        <p className="text-[0.72rem] sm:text-[0.68rem] uppercase tracking-[0.2em] text-teal">
          {event.institution}
        </p>
        <h3 className="mt-1.5 font-display text-xl leading-snug text-foreground">{event.name}</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          {event.date} · {event.photos} {photosLabel}
        </p>
        <span className="spectrum-border mt-3 inline-flex rounded-full px-3 py-1 text-xs text-foreground">
          {pricePrefix}
          {event.pricePerPhoto}
        </span>
      </div>
    </>
  );

  return (
    <motion.div
      initial={{ opacity: 0, y: 26 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.55, delay: index * 0.07 }}
    >
      {locked && onLockedClick ? (
        <button type="button" onClick={() => onLockedClick(event)} className={cardClass}>
          {body}
        </button>
      ) : (
        <Link to="/events/$slug" params={{ slug: event.slug }} className={cardClass}>
          {body}
        </Link>
      )}
    </motion.div>
  );
}
