// Provisional: replace with generated API types

export type UploadConstraints = {
  maxBytes: number;
  maxPages: number;
  acceptedExtensions: readonly string[];
  acceptedMimeTypes: readonly string[];
};

export type UploadViewState =
  | { kind: "idle" }
  | { kind: "uploading"; fileName: string; fileSizeBytes: number }
  | { kind: "wrong-type"; fileName: string }
  | { kind: "too-large"; fileName: string; fileSizeBytes: number }
  | { kind: "rate-limited"; retryAfterSeconds: number };

export const UPLOAD_CONSTRAINTS: UploadConstraints = {
  maxBytes: 2 * 1024 * 1024,
  maxPages: 3,
  acceptedExtensions: [".pdf", ".docx"],
  acceptedMimeTypes: [
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ],
};

export const SAMPLE_UPLOAD_STATES: Record<UploadViewState["kind"], UploadViewState> = {
  idle: { kind: "idle" },
  uploading: {
    kind: "uploading",
    fileName: "Maya_Chen_Resume_2026.pdf",
    fileSizeBytes: 428_032,
  },
  "wrong-type": {
    kind: "wrong-type",
    fileName: "Maya_Chen_Resume_Scan.png",
  },
  "too-large": {
    kind: "too-large",
    fileName: "Maya_Chen_Portfolio_CV.pdf",
    fileSizeBytes: 3_565_158,
  },
  "rate-limited": {
    kind: "rate-limited",
    retryAfterSeconds: 420,
  },
};
