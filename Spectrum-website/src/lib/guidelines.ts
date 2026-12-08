import type { IdCardCopy, PortalCopy } from "./data/defaults";

/** What a guidelines popup says; each workspace section has its own, set in the admin. */
export type Guidelines = {
  title: string;
  intro: string;
  points: string;
  outro: string;
  dismiss: string;
};

/** Class Photographs (titles). */
export const titleGuidelines = (copy: PortalCopy): Guidelines => ({
  title: copy.guidelinesTitle,
  intro: copy.guidelinesIntro,
  points: copy.guidelinesPoints,
  outro: copy.guidelinesOutro,
  dismiss: copy.guidelinesDismiss,
});

/** Class Photographs, a photo sent back For Approval. */
export const approvalGuidelines = (copy: PortalCopy): Guidelines => ({
  title: copy.approvalGuidelinesTitle,
  intro: copy.approvalGuidelinesIntro,
  points: copy.approvalGuidelinesPoints,
  outro: copy.approvalGuidelinesOutro,
  dismiss: copy.approvalGuidelinesDismiss,
});

/** Individual Photographs (naming students). */
export const rosterGuidelines = (copy: PortalCopy): Guidelines => ({
  title: copy.rosterGuidelinesTitle,
  intro: copy.rosterGuidelinesIntro,
  points: copy.rosterGuidelinesPoints,
  outro: copy.rosterGuidelinesOutro,
  dismiss: copy.rosterGuidelinesDismiss,
});

/** The ID Card page (requesting a duplicate card). */
export const idCardGuidelines = (copy: IdCardCopy): Guidelines => ({
  title: copy.guidelinesTitle,
  intro: copy.guidelinesIntro,
  points: copy.guidelinesPoints,
  outro: copy.guidelinesOutro,
  dismiss: copy.guidelinesDismiss,
});
