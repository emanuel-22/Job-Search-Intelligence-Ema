import type { Metadata } from "next";

import { ProfileView } from "./profile-view";

export const metadata: Metadata = { title: "Perfil profesional · Job Search Intelligence" };

export default function ProfilePage() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-8 px-6 py-10">
      <ProfileView />
    </main>
  );
}
