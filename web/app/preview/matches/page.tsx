import type { Metadata } from "next";

import { SAMPLE_MATCHES } from "./fixtures";
import { MatchesScreen } from "./matches-screen";

export const metadata: Metadata = {
  title: "Ranked matches (preview) · Resume matcher",
  robots: { index: false, follow: false },
};

export default function MatchesPreviewPage() {
  return <MatchesScreen fixture={SAMPLE_MATCHES} />;
}
