/**
 * Parent access: the passes this browser holds, one per institution.
 *
 * An institution's events and photos open only to its parents. They verify
 * once with the username and password the institution gave them; the backend
 * answers with a signed pass for that institution, kept here in localStorage
 * until it expires (or the institution's password changes, which the backend
 * refuses with a 401 and we forget the pass). Galleries, sharp event covers
 * and new orders send it as a Bearer token.
 *
 * In demo mode (no backend) any username and password "verifies".
 */
import { useEffect } from "react";
import { ApiError, apiFetch, hasApi } from "./api";
import { createStore, useClientStore, useStore } from "./portal-store";

type Pass = { token: string; expiresAt: number };
type Passes = Record<string, Pass>;

const KEY = "spectrum.parent-access";

function read(): Passes {
  if (typeof window === "undefined") return {};
  try {
    const raw = JSON.parse(window.localStorage.getItem(KEY) || "{}") as Passes;
    const now = Date.now();
    return Object.fromEntries(Object.entries(raw).filter(([, p]) => p && p.expiresAt > now));
  } catch {
    return {};
  }
}

export const passStore = createStore<Passes>(read());

function save(next: Passes) {
  passStore.set(next);
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    /* storage unavailable: the pass lasts until the tab closes */
  }
}

/** The live pass for this institution, or "" when the parent must verify. */
export function parentToken(institutionId: string): string {
  const pass = passStore.get()[institutionId];
  return pass && pass.expiresAt > Date.now() ? pass.token : "";
}

/** The backend refused this pass (expired, or a new password): forget it. */
export function forgetPass(institutionId: string) {
  const { [institutionId]: _gone, ...rest } = passStore.get();
  save(rest);
}

/** Checks the parents' login for one institution and remembers the pass. */
export async function verifyParent(
  institutionId: string,
  username: string,
  password: string,
): Promise<void> {
  if (!username.trim() || !password) throw new ApiError(400, "");
  const result = hasApi
    ? await apiFetch<{ token: string; expiresIn: number }>("/api/parents/verify/", {
        method: "POST",
        json: { institution: institutionId, username: username.trim(), password },
      })
    : { token: "demo", expiresIn: 30 * 24 * 3600 };
  save({
    ...passStore.get(),
    [institutionId]: { token: result.token, expiresAt: Date.now() + result.expiresIn * 1000 },
  });
}

/**
 * Institutions this browser may open. Empty during server rendering and
 * hydration (passes live in localStorage), so every card starts locked.
 */
export function useUnlocked(): Set<string> {
  const passes = useClientStore(passStore, EMPTY);
  const now = Date.now();
  return new Set(Object.keys(passes).filter((id) => passes[id]!.expiresAt > now));
}

const EMPTY: Passes = {};

/** Is the error the backend asking for (or refusing) a parent pass? */
export function isPassError(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 401;
}

/* ---------------- Sharp covers ---------------- */

/** event slug -> its sharp cover, for institutions this browser has verified. */
const coverStore = createStore<Record<string, string>>({});
const requested = new Set<string>();

function loadCovers(institutionId: string) {
  const token = parentToken(institutionId);
  if (!hasApi || !token || requested.has(institutionId)) return;
  requested.add(institutionId);
  apiFetch<{ covers: { slug: string; image: string }[] }>(
    `/api/parents/${encodeURIComponent(institutionId)}/covers/`,
    { token },
  )
    .then(({ covers }) =>
      coverStore.set((prev) => ({
        ...prev,
        ...Object.fromEntries(covers.filter((c) => c.image).map((c) => [c.slug, c.image])),
      })),
    )
    .catch((error: unknown) => {
      requested.delete(institutionId);
      if (isPassError(error)) forgetPass(institutionId);
    });
}

/** Sharp covers (by event slug) for whichever of these institutions are verified. */
export function useSharpCovers(institutionIds: string[]): Record<string, string> {
  const unlocked = useUnlocked();
  const key = [...new Set(institutionIds)]
    .filter((id) => unlocked.has(id))
    .sort()
    .join(",");
  useEffect(() => {
    key.split(",").filter(Boolean).forEach(loadCovers);
  }, [key]);
  return useStore(coverStore);
}
