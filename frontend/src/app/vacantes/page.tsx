import type { Metadata } from "next";
import { Suspense } from "react";

import { PostingsView } from "./postings-view";

export const metadata: Metadata = { title: "Vacantes · Job Search Intelligence" };

export default function PostingsPage() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-6 py-10">
      {/* PostingsView reads the filters from the URL (useSearchParams): the Suspense boundary
          keeps the rest of the page prerendered while that part renders in the browser. */}
      <Suspense fallback={<p>Cargando vacantes…</p>}>
        <PostingsView />
      </Suspense>
    </main>
  );
}
