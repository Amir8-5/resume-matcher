import type { Metadata } from "next";

import { UPLOAD_CONSTRAINTS } from "./fixtures";
import { UploadScreen } from "./upload-screen";

export const metadata: Metadata = {
  title: "Upload resume (preview) · Resume matcher",
  robots: { index: false, follow: false },
};

export default function UploadPreviewPage() {
  return <UploadScreen constraints={UPLOAD_CONSTRAINTS} />;
}
