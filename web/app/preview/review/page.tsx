import type { Metadata } from "next";

import { SAMPLE_PARSED_RESUME } from "./fixtures";
import { ReviewScreen } from "./review-screen";

export const metadata: Metadata = {
  title: "Review resume (preview) · Resume matcher",
  robots: { index: false, follow: false },
};

export default function ReviewPreviewPage() {
  return <ReviewScreen resume={SAMPLE_PARSED_RESUME} />;
}
