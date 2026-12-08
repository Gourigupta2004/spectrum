/**
 * The Help page: the User Guide for Institutions. The team uploads the guide's
 * PDF in the admin (Website content › Help page) and the backend reads it into
 * this shape. `builtInGuide` is the edition the site was built with, shown when
 * the site runs without the backend or before any PDF has been uploaded; its
 * screenshots are in public/help.
 */
import { apiFetch, hasApi } from "./api";

export type GuideNote = { kind: string; text: string };

export type GuideStep = {
  /** Two digits, as printed: "01" … "18". */
  number: string;
  /** The step's heading on its own page. */
  title: string;
  /** The step's line in its part's list, which is not always the heading. */
  listed: string;
  points: string[];
  note?: GuideNote | null;
  /** Empty when the guide had no screenshot on that page. */
  image: string;
  width?: number;
  height?: number;
};

export type GuidePart = {
  letter: string;
  /** Title on the part's opening page. */
  title: string;
  /** Title in "How to use this guide". */
  shortTitle: string;
  range: string;
  /** The line beside the part in "How to use this guide". */
  summary: string;
  intro: string;
  /** A boxed note on the part's opening page. */
  aside?: { title: string; text: string } | null;
  steps: GuideStep[];
};

export type Guide = {
  cover: { title: string; subtitle: string; sections: string[]; warnings: string[] };
  howTo: {
    title: string;
    /** A boxed note among the parts, shown above the part whose letter is `before`. */
    nextStage?: { title: string; text: string[]; before: string } | null;
    closing: string;
  };
  parts: GuidePart[];
  /** The closing page. */
  help: { title: string; text: string };
};

export type HelpData = { guide: Guide; pdf: string };

export const partId = (part: GuidePart) => `part-${part.letter.toLowerCase()}`;

/** The guide on the site: the uploaded PDF's, or the built-in edition without one. */
export async function getHelp(): Promise<HelpData> {
  if (hasApi) {
    const data = await apiFetch<{ guide: Guide | null; pdf: string }>("/api/pages/help/");
    if (data.guide?.parts?.length) return { guide: data.guide, pdf: data.pdf };
  }
  return { guide: builtInGuide, pdf: "" };
}

const cover: Guide["cover"] = {
  title: "USER GUIDE FOR INSTITUTIONS",
  subtitle: "A Clear Step by Step Guide to the Portal",
  sections: ["CLASS PHOTOGRAPHS", "INDIVIDUAL PHOTOGRAPHS", "FINAL APPROVAL"],
  warnings: [
    "Prepared for authorised representatives only",
    "Please keep your institutions login credentials secure",
  ],
};

const howTo: Guide["howTo"] = {
  title: "HOW TO USE THIS GUIDE",
  nextStage: {
    title: "THE NEXT STAGE",
    before: "D",
    text: [
      "After completing Parts B and C, Spectrum will proceed to prepare the final images and notify your institution of the same. These will once again be available on the same portal in the “Class Photograph” section.",
      "Part D explains how to review these, request corrections if any, and to approve the final images for processing.",
    ],
  },
  closing: "The steps are numbered consecutively to make the workflow easy to follow.",
};

const help: Guide["help"] = {
  title: "Still need assistance ?",
  text: "Please contact with your Spectrum representative using the communication channel provided to your institution.",
};

const shot = (n: number, width: number, height: number) => ({
  image: `/help/step-${String(n).padStart(2, "0")}.jpg`,
  width,
  height,
});

const parts: GuidePart[] = [
  {
    letter: "A",
    title: "LOGGING IN",
    shortTitle: "LOGGING IN",
    range: "Steps 01–03",
    summary: "Access your institution’s dedicated workspace.",
    intro: "Access the Spectrum portal and sign in to your institution’s dedicated workspace.",
    steps: [
      {
        number: "01",
        title: "Open the Spectrum website",
        listed: "Open the Spectrum website",
        points: [
          "Use a laptop or desktop computer for the best experience.",
          "Open your preferred web browser.",
          "Visit spectrumphotographics.in. The Spectrum home page will appear.",
        ],
        ...shot(1, 1564, 757),
      },
      {
        number: "02",
        title: "Open the Institutional Portal",
        listed: "Open the Institutional Portal",
        points: [
          "Select “INSTITUTION PORTAL” from the navigation menu at the top right of the page.",
          "If prompted, enter the email address provided to you by your institution.",
          "Continue to your institution’s dedicated portal.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "Use only the email address authorised by your institution. Any other will not work.",
        },
        ...shot(2, 1564, 762),
      },
      {
        number: "03",
        title: "Sign in with your institution’s credentials",
        listed: "Sign in with your institution’s credentials to access",
        points: [
          "Enter the INSTITUTION ID provided to you by your institution.",
          "Enter the PASSWORD provided to you by your institution.",
          "Select “LOG IN” to open your institution’s dedicated workspace.",
        ],
        note: {
          kind: "CAUTION",
          text: "Keep the login credentials confidential. Do not share them unless your institution has expressly authorised you to do so. Misuse may cause breach of personal and confidential data and may breach privacy rules of your institution.",
        },
        ...shot(3, 1564, 760),
      },
    ],
  },
  {
    letter: "B",
    title: "GROUP / CLASS PHOTOGRAPH",
    shortTitle: "CLASS PHOTOGRAPHS",
    range: "Steps 04–09",
    summary: "Enter, review and submit title for the class photographs.",
    intro: "Enter, review and submit the titles for your school’s group and class photographs.",
    steps: [
      {
        number: "04",
        title: "Open Class Photographs",
        listed: "Open Class Photographs",
        points: [
          "From the institution workspace, select “CLASS PHOTOGRAPHS”.",
          "Use this section to provide and review titles for your group and class photographs.",
        ],
        ...shot(4, 1564, 765),
      },
      {
        number: "05",
        title: "Read the Title Guidelines",
        listed: "Read the Title Guidelines",
        points: [
          "Read the TITLE GUIDELINES carefully before proceeding further and entering any information. It is important that these are followed thoroughly.",
          "Keep a verified list of student names handy. This is to ensure that no incorrect spellings are forwarded to us.",
          "Confirm the correct names, salutations and designations of faculty members which should be the same throughout. It will be helpful if the administration can provide these for all to follow.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "Follow the Guidelines. All information must be entered in proper format as specified. Titles given here by you are locked once submitted so please check the given information prior to submission. If needed, you can refer back to these guidelines anytime by clicking upon the “View Guidelines” button.",
        },
        ...shot(5, 1564, 756),
      },
      {
        number: "06",
        title: "Select your class",
        listed: "Select your class",
        points: [
          "Locate your class in the TITLE WORKSPACE.",
          "Click on it to proceed to the next page.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "This page may show more than one class / photograph. Enter and work only on the one that you are authorised to. Needlessly entering other images may cause irreparable damage to the work done by your colleagues.",
        },
        ...shot(6, 1564, 760),
      },
      {
        number: "07",
        title: "Enter the title",
        listed: "Enter the title as per the Guidelines",
        points: [
          "In the TITLE field, enter names in the same order as they appear in the photograph, reading from left to right and top to bottom.",
          "Enter each row as a separate paragraph, prefixed with “Row 1”, “Row 2”, “Row 3”, and so on.",
          "Enter the names of the faculty members in their correct positions, with the appropriate salutation and designation; even in case some are not found seated and their chairs vacant.",
          "Complete the mandatory authentication details : your name, mobile number and email address. You cannot proceed further until these have been filled in.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "Authentication data is mandatory. Apart from authentication, these instantly verify and send you a copy of the data you have provided here.",
        },
        ...shot(7, 1564, 761),
      },
      {
        number: "08",
        title: "Review and submit the title",
        listed: "Review your submission",
        points: [
          "Click the REVIEW button to check your entries one last time prior to submission. No changes / corrections will be possible hereafter.",
          "Once reviewed, click the SUBMIT button to close.",
          "Upon successful submission, you will automatically receive an e_mail with a copy of the data provided for your record. Please keep this safe.",
        ],
        note: {
          kind: "CAUTION",
          text: "“Submit” locks the information provided by you and sends it to us for processing. As this can no longer be modified, it is important that it is reviewd thoroughly prior to submitting. If you are not sure of any part, exit now and return at a later time. Your photograph will not be locked and still available.",
        },
        ...shot(8, 1564, 763),
      },
      {
        number: "09",
        title: "After submission",
        listed: "Confirm successful submission",
        points: [
          "Return to the TITLE WORKSPACE.",
          "Locate your class photograph thumbnail and confirm that it displays the “SUBMITTED” status and can no longer be opened.",
          "Check the email address you provided for a copy of the submitted information received there. Please keep this safe.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "If the status does not show “Submitted” and the photograph can still be accessed, try steps 7-8 again or connect with support instead of assuming that the submission is complete.",
        },
        ...shot(9, 1564, 764),
      },
    ],
  },
  {
    letter: "C",
    title: "INDIVIDUAL PHOTOGRAPHS",
    shortTitle: "INDIVIDUAL PHOTOGRAPHS",
    range: "Steps 10–15",
    summary: "Name each of the student portrait and manage those absent.",
    intro: "Identify the student portraits, add absentees where necessary and submit their names.",
    steps: [
      {
        number: "10",
        title: "Open Individual Photographs",
        listed: "Open Individual Photographs",
        points: [
          "Return to your institution workspace.",
          "Select “INDIVIDUAL PHOTOGRAPHS”.",
          "Use this section to individually identify each student by entering his/her name beneath the corresponding portrait.",
        ],
        ...shot(10, 1564, 765),
      },
      {
        number: "11",
        title: "Read the Naming Guidelines",
        listed: "Read the Naming Guidelines",
        points: [
          "Read the NAMING GUIDELINES carefully before starting. Please note that these guidelines are different from the one given for the Title / Class Photographs.",
          "Keep a verified student name list ready prior to starting. This will help you complete the process easily",
          "Be prepared with suitable, good-quality photographs of students who were absent on the day photographs were taken. Specifications for these are given in the guidelines",
        ],
        note: {
          kind: "IMPORTANT",
          text: "Follow the Guidelines. All information must be entered in proper format as specified. Names given here by you are locked once submitted so please check the given information prior to submission. If needed, you can refer back to these guidelines anytime by clicking upon the “View Guidelines” button.",
        },
        ...shot(11, 1564, 761),
      },
      {
        number: "12",
        title: "Select your class",
        listed: "Select your class",
        points: [
          "Locate your class in the displayed thumbnails.",
          "Click on it to proceed to the next page",
        ],
        note: {
          kind: "IMPORTANT",
          text: "This page may show more than one class thumbnail. Enter and work only on the one that you are authorised to. Needlessly entering other sections may cause irreparable damage to the work done by your colleagues.",
        },
        ...shot(12, 1564, 765),
      },
      {
        number: "13",
        title: "Enter each student’s name",
        listed: "Enter each student’s name as per the Guidelines",
        points: [
          "Enter each student’s name in the field directly below the portrait. Type the name as it should appear in the final print/card.",
          "Press ENTER to save the name and move to the next photograph. A green checkmark will appear on the image.",
          "If a particular photograph is not required for any reason, leave it as it is and move on to the next.",
          "If a particular student does not belong to your class and has been erronously placed there, prefix his/her name with the correct class/section as directed in the guidelines.",
          "For a student absent on the day photographs were taken, select “ADD ABSENTEES” and upload his/her photograph from your desktop. These photographs will appear at the bottom of the list. You may now proceed to name them same as the rest.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "Use good-quality photographs for the absentees, specifications are given in the Guidelines. Check the correct student portrait and spelling before moving on.",
        },
        ...shot(13, 1533, 746),
      },
      {
        number: "14",
        title: "Review and submit the student names",
        listed: "Review and submit",
        points: [
          "Complete the mandatory authentication details : your name, mobile number and email address. You cannot proceed further until these have been filled in.",
          "Select “REVIEW” and check that the information provided is accurate.",
          "Once verified, select “SUBMIT”.",
        ],
        note: {
          kind: "CAUTION",
          text: "Submission locks the section. Please ensure accuracy before submitting. Authentication data is mandatory. Apart from authentication, these instantly verify and send you a copy of the data you have provided here.",
        },
        ...shot(14, 1564, 765),
      },
      {
        number: "15",
        title: "Use the post-submission editing window",
        listed: "Use the post-submission editing window",
        points: [
          "After submission, a countdown timer will appear at the top of the page.",
          "During this additional time window, you may return to name remaining photos or add those of missed absent students.",
          "Previously submitted names remain locked and cannot be edited here.",
          "The data will locked and automatically submitted upon the expiry of the timer. So please be careful to complete the process within the given window.",
        ],
        note: {
          kind: "CAUTION",
          text: "This additional window is primarily for adding absentees. Do not rely upon this window to make corrections to the previously submitted data. The data is locked and automatically submitted upon the expiry of the timer.",
        },
        ...shot(15, 1564, 756),
      },
    ],
  },
  {
    letter: "D",
    title: "FINAL DESIGN REVIEW & APPROVAL",
    shortTitle: "REVIEW & APPROVAL",
    range: "Steps 16–18",
    summary: "Review the completed design, request corrections and approve.",
    intro: "Review the completed design, communicate any corrections and provide final approval.",
    aside: {
      title: "SPECTRUM'S DESIGN STAGE",
      text: "Once the submissions as per Parts B and C have been completed by all concerned, we will proceed with designing the final images. Upon completion the fresh images will again be uploaded on the portal and your institution informed of the same. You may then follow Part D to review, request any minor corrections and provide final approval.",
    },
    steps: [
      {
        number: "16",
        title: "Open the class marked “For Approval”",
        listed: "Open the class marked For Approval",
        points: [
          "Wait for your Institute to inform you that the completed photographs are ready for review.",
          "Locate your class in the TITLE WORKSPACE. You will now see a “FOR APPROVAL” banner across each thumbnail.",
          "Click on it to proceed to the next page.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "This page may show more than one thumbnail. Enter and work only on the one that you are authorised to. Needlessly entering other images may cause irreparable damage to the work done by your colleagues.",
        },
        ...shot(16, 1564, 765),
      },
      {
        number: "17",
        title: "Review the design and request corrections",
        listed: "Review the design and request corrections",
        points: [
          "Examine the designed photograph carefully. If no corrections are needed, type “Approved “ in the space provided.",
          "In case any corrections are needed, provide these instead in the space provided. Identify the relevant row and clearly state the correction to be made. e.g. “In Row 1 change Rakesh Gupta to Rakesh Garg“ or “Insert the name of Rakesh Gupta after Pranav Saxena“.",
          "Please do not give complete data all over again. This will delay the task.",
          "Click the REVIEW button to check your corrections one last time prior to submission. No changes / corrections will be possible hereafter. Once reviewed, click the SUBMIT button to close.",
        ],
        note: {
          kind: "CAUTION",
          text: "“Submit” locks the information provided by you and sends it to us as Approved. As this can no longer be modified, it is important that it is reviewd thoroughly prior to submission. If you are not sure of any part, exit now and return at a later time. Your photograph will not be locked and still available.",
        },
        ...shot(17, 1564, 763),
      },
      {
        number: "18",
        title: "Confirm final approval",
        listed: "Confirm final approval",
        points: [
          "Return to the Title Workspace and confirm that the thumbnail now displays a “APPROVED” banner.",
        ],
        note: {
          kind: "IMPORTANT",
          text: "Approval is the final confirmation that the photograph is accepted for production. the status does not show “Submitted” and the photograph can still be accessed, try steps 16-17 again or connect with support instead of assuming that the submission is complete.",
        },
        ...shot(18, 1564, 765),
      },
    ],
  },
];

export const builtInGuide: Guide = { cover, howTo, parts, help };
