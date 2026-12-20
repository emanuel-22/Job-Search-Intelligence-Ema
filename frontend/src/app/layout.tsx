import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Job Search Intelligence",
  description:
    "Descubrimiento de vacantes, evaluación de compatibilidad y seguimiento de candidaturas.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="es" className="h-full antialiased">
      <body className="flex min-h-full flex-col bg-zinc-50 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:rounded focus:bg-white focus:px-3 focus:py-2 focus:text-zinc-900"
        >
          Saltar al contenido
        </a>
        <nav
          aria-label="Principal"
          className="border-b border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900"
        >
          <ul className="mx-auto flex w-full max-w-5xl gap-6 px-6 py-3 text-sm font-medium">
            <li>
              <Link href="/" className="hover:text-indigo-600 dark:hover:text-indigo-400">
                Inicio
              </Link>
            </li>
            <li>
              <Link href="/vacantes" className="hover:text-indigo-600 dark:hover:text-indigo-400">
                Vacantes
              </Link>
            </li>
            <li>
              <Link
                href="/candidaturas"
                className="hover:text-indigo-600 dark:hover:text-indigo-400"
              >
                Candidaturas
              </Link>
            </li>
            <li>
              <Link
                href="/inteligencia"
                className="hover:text-indigo-600 dark:hover:text-indigo-400"
              >
                Inteligencia
              </Link>
            </li>
            <li>
              <Link href="/busquedas" className="hover:text-indigo-600 dark:hover:text-indigo-400">
                Búsquedas
              </Link>
            </li>
            <li>
              <Link href="/fuentes" className="hover:text-indigo-600 dark:hover:text-indigo-400">
                Fuentes
              </Link>
            </li>
            <li>
              <Link href="/perfil" className="hover:text-indigo-600 dark:hover:text-indigo-400">
                Perfil
              </Link>
            </li>
          </ul>
        </nav>
        {children}
      </body>
    </html>
  );
}
