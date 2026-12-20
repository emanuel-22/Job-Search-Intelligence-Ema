type Status = "done" | "review" | "pending";

const roadmap: { iteration: number; label: string; status: Status }[] = [
  { iteration: 0, label: "Fundaciones y documentación", status: "done" },
  { iteration: 1, label: "Perfil profesional, fuentes y CVs base", status: "review" },
  { iteration: 2, label: "Ingesta manual, normalización y deduplicación", status: "pending" },
  { iteration: 3, label: "Búsqueda incremental bajo demanda", status: "pending" },
  { iteration: 4, label: "Matching determinista y explicable", status: "pending" },
  { iteration: 5, label: "Dashboard de oportunidades", status: "pending" },
  { iteration: 6, label: "Seguimiento de postulaciones", status: "pending" },
  { iteration: 7, label: "Career Intelligence básico", status: "pending" },
];

const STATUS_LABEL: Record<Status, string> = {
  done: "Completada",
  review: "En revisión",
  pending: "Pendiente",
};

const STATUS_CLASS: Record<Status, string> = {
  done: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-100",
  review: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-100",
  pending: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
};

export default function Home() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 px-6 py-16">
      <header className="flex flex-col gap-2">
        <p className="text-sm font-medium uppercase tracking-wide text-indigo-600 dark:text-indigo-400">
          Job Search Intelligence System
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">Panel en construcción</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          El dashboard de oportunidades se implementa de forma incremental. Estado del MVP:
        </p>
      </header>
      <section aria-labelledby="roadmap-title">
        <h2 id="roadmap-title" className="sr-only">
          Roadmap del MVP
        </h2>
        <ol className="flex flex-col gap-2">
          {roadmap.map((item) => (
            <li
              key={item.iteration}
              className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-4 py-3 dark:border-zinc-800 dark:bg-zinc-900"
            >
              <span>
                <span className="font-mono text-sm text-zinc-500">It. {item.iteration}</span>{" "}
                {item.label}
              </span>
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_CLASS[item.status]}`}
              >
                {STATUS_LABEL[item.status]}
              </span>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
