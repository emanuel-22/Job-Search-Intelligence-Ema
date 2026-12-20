import type { Metadata } from "next";

import { IntelligenceView } from "./intelligence-view";

export const metadata: Metadata = { title: "Inteligencia de carrera · Job Search Intelligence" };

export default function IntelligencePage() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-6 py-10">
      <IntelligenceView />
    </main>
  );
}
