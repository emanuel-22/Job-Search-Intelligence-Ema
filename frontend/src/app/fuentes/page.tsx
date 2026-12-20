import type { Metadata } from "next";

import { SourcesView } from "./sources-view";

export const metadata: Metadata = { title: "Fuentes · Job Search Intelligence" };

export default function SourcesPage() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-6 py-10">
      <SourcesView />
    </main>
  );
}
