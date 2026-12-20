import type { Metadata } from "next";

import { ApplicationsView } from "./applications-view";

export const metadata: Metadata = { title: "Candidaturas · Job Search Intelligence" };

export default function ApplicationsPage() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-6 py-10">
      <ApplicationsView />
    </main>
  );
}
