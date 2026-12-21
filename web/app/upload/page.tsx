import type { Metadata } from "next";

import { UploadFlow } from "./upload-flow";

export const metadata: Metadata = {
  title: "Upload resume — Resume matcher",
  description: "Upload a PDF or DOCX resume to match against Canadian job postings.",
};

export default function UploadPage() {
  return <UploadFlow />;
}
