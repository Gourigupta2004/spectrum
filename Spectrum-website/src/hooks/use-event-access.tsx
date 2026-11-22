import { useCallback, useState, type ReactNode } from "react";
import { useNavigate } from "@tanstack/react-router";
import { ParentGateDialog } from "@/components/spectrum/parent-gate";
import { useSharpCovers, useUnlocked } from "@/lib/parent-access";
import type { Institution, SpectrumEvent } from "@/lib/spectrum-data";

/**
 * For a page of event cards: which are locked, their sharp covers once
 * verified, and the popup a locked card opens — verifying there goes
 * straight on to that event's gallery.
 */
export function useEventAccess(
  events: SpectrumEvent[],
  institutions: Institution[],
): {
  cardProps: (event: SpectrumEvent) => {
    locked: boolean;
    image: string | undefined;
    onLockedClick: (event: SpectrumEvent) => void;
  };
  dialog: ReactNode;
} {
  const navigate = useNavigate();
  const unlocked = useUnlocked();
  const covers = useSharpCovers(events.map((e) => e.institutionId));
  const [pending, setPending] = useState<SpectrumEvent | null>(null);
  const close = useCallback(() => setPending(null), []);

  const inst = pending ? institutions.find((i) => i.id === pending.institutionId) : undefined;
  const dialog = (
    <ParentGateDialog
      institution={
        pending
          ? {
              id: pending.institutionId,
              name: inst?.name ?? pending.institution,
              parentAccess: inst?.parentAccess,
            }
          : null
      }
      onClose={close}
      onVerified={() => {
        const slug = pending?.slug;
        setPending(null);
        if (slug) navigate({ to: "/events/$slug", params: { slug } });
      }}
    />
  );
  return {
    cardProps: (event) => ({
      locked: !unlocked.has(event.institutionId),
      image: covers[event.slug],
      onLockedClick: setPending,
    }),
    dialog,
  };
}
