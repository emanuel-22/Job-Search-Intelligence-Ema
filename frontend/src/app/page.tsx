const roadmap = [
  { iteration: 0, label: "Fundaciones y documentación", done: true },
  { iteration: 1, label: "Modelo de datos y perfil profesional", done: false },
  { iteration: 2, label: "Pipeline de ingesta de vacantes", done: false },
  { iteration: 3, label: "Ejecución diaria automatizada", done: false },
  { iteration: 4, label: "Motor de evaluación con IA", done: false },
  { iteration: 5, label: "Dashboard de oportunidades", done: false },
  { iteration: 6, label: "Exportación CSV y reportes HTML", done: false },
];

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
                className={
                  item.done
                    ? "rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-900 dark:text-emerald-100"
                    : "rounded-full bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                }
              >
                {item.done ? "Completada" : "Pendiente"}
              </span>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
