import type { Metadata } from "next";

import { SearchHistoryView } from "./search-history-view";

export const metadata: Metadata = { title: "Búsquedas · Job Search Intelligence" };

export default function SearchHistoryPage() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-6 py-10">
      <SearchHistoryView />
    </main>
  );
}
