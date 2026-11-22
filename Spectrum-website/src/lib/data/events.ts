import { notFound } from "@tanstack/react-router";
import { ApiError, apiFetch, hasApi } from "../api";
import { forgetPass, parentToken } from "../parent-access";
import {
  BUNDLE_PRICE,
  bundleSavings,
  events,
  galleryEvent,
  galleryPhotos,
  galleryVideos,
  institutions,
  VIDEO_PRICE,
  type Institution,
  type Photo,
  type SpectrumEvent,
  type Video,
} from "../spectrum-data";
import { fill } from "../text";
import { eventsCopy, galleryCopy, type EventsCopy, type GalleryCopy } from "./defaults";
import { noCharges, type Charges } from "./orders";
import type { Seo } from "./site";

/** An institution type as a filter chip: id matches Institution.type, label is what the chip says. */
export type InstitutionType = { id: string; label: string };

export type EventsData = {
  seo: Seo;
  copy: EventsCopy;
  types: InstitutionType[];
  events: SpectrumEvent[];
  institutions: Institution[];
};

const fallbackTypes: InstitutionType[] = [
  { id: "school", label: "Schools" },
  { id: "college", label: "Colleges" },
];

export type EventDetail = SpectrumEvent & { bundlePrice: number; bundleSavings: number };
export type GalleryData = {
  event: EventDetail;
  photos: Photo[];
  videos: Video[];
  seo: Seo;
  copy: GalleryCopy;
  /** Percentages added on top of the prices at checkout, set in the admin. */
  charges: Charges;
};

/**
 * A gallery the parent hasn't verified for: which institution's login opens
 * it. `seo` keeps the tab title sensible meanwhile.
 */
export type LockedGallery = {
  locked: true;
  institution: { id: string; name: string; parentAccess?: boolean | undefined };
  seo: Seo;
};

// event slug -> institution id, from every events list seen, so a gallery is
// asked for with the right pass the first time.
const eventInstitution = new Map<string, string>();
export function rememberEvents(list: SpectrumEvent[]) {
  for (const e of list) eventInstitution.set(e.slug, e.institutionId);
}

export async function getEvents(): Promise<EventsData> {
  if (hasApi) {
    const data = await apiFetch<EventsData>("/api/events/");
    rememberEvents(data.events);
    return { ...data, copy: { ...eventsCopy, ...data.copy }, types: data.types ?? fallbackTypes };
  }
  return {
    seo: {
      title: "All Events — Spectrum Event Photography",
      description:
        "Browse every school and college event captured by Spectrum — annual days, sports meets, graduations and cultural fests.",
      ogTitle: "All Events — Spectrum",
      ogDescription: "Browse every school and college event captured by Spectrum.",
    },
    copy: eventsCopy,
    types: fallbackTypes,
    events,
    institutions,
  };
}

function locked(institution: LockedGallery["institution"]): LockedGallery {
  return {
    locked: true,
    institution,
    seo: { title: `${institution.name} — Spectrum`, description: "" },
  };
}

/** Galleries need the parent's pass for the event's institution (lib/parent-access). */
export async function getEvent(slug: string): Promise<GalleryData | LockedGallery> {
  if (hasApi) {
    const url = `/api/events/${encodeURIComponent(slug)}/`;
    const hinted = eventInstitution.get(slug);
    let token = hinted ? parentToken(hinted) : "";
    for (let attempt = 0; ; attempt++) {
      try {
        const data = await apiFetch<GalleryData>(url, token ? { token } : {});
        return {
          ...data,
          copy: { ...galleryCopy, ...data.copy },
          videos: data.videos ?? [],
          charges: data.charges ?? noCharges,
        };
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) throw notFound();
        const institution =
          error instanceof ApiError && error.status === 401
            ? (error.data["institution"] as LockedGallery["institution"] | undefined)
            : undefined;
        if (!institution) throw error;
        eventInstitution.set(slug, institution.id);
        const pass = parentToken(institution.id);
        // Sent and still refused: expired, or the institution changed its password.
        if (pass && pass === token) forgetPass(institution.id);
        else if (pass && attempt === 0) {
          token = pass;
          continue;
        }
        return locked(institution);
      }
    }
  }
  // Demo mode: every slug shows the one hardcoded gallery, behind the gate of
  // the institution the slug's event belongs to.
  const listed = events.find((e) => e.slug === slug) ?? galleryEvent;
  if (!parentToken(listed.institutionId))
    return locked({ id: listed.institutionId, name: listed.institution });
  const event = galleryEvent;
  const vars = { event: event.name, institution: event.institution };
  return {
    event: { ...event, bundlePrice: BUNDLE_PRICE, bundleSavings, pricePerVideo: VIDEO_PRICE },
    photos: galleryPhotos,
    videos: galleryVideos,
    seo: {
      title: fill(galleryCopy.seoTitleTemplate, vars),
      description: fill(galleryCopy.seoDescriptionTemplate, vars),
    },
    copy: galleryCopy,
    charges: noCharges,
  };
}
