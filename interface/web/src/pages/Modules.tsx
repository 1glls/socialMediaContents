import { ArrowRight } from 'lucide-react'
import { useApi } from '../lib/api'
import type { Module, Sortie } from '../lib/types'
import { Badge, Carte, Chargement, EnTete, Icone } from '../ui'

export default function Modules() {
  const { donnees } = useApi<{ sorties: Sortie[]; modules: Module[] }>('/api/sorties')
  if (!donnees) return <Chargement />
  return (
    <>
      <EnTete titre="Modules" sous="Ce que la chaîne sait faire aujourd’hui, et les chantiers prévus. Un module se branche ici sans changer le reste." />
      <h2 className="titre-section mb-3">Disponibles</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {donnees.sorties.map((s) => (
          <Carte key={s.id} className="p-4">
            <div className="flex items-center gap-2.5"><span className="grid h-8 w-8 place-items-center rounded-lg bg-zinc-900 text-or dark:bg-or/15"><Icone nom={s.icone} className="h-4 w-4" /></span><span className="text-[14px] font-semibold">{s.libelle}</span></div>
            <p className="mt-2.5 text-[12.5px] leading-relaxed text-zinc-500 dark:text-zinc-400">{s.description}</p>
          </Carte>
        ))}
      </div>
      <h2 className="titre-section mb-3 mt-10">À venir</h2>
      <div className="grid gap-4 md:grid-cols-2">
        {donnees.modules.map((m) => (
          <Carte key={m.id} className="relative overflow-hidden p-5">
            <div className="absolute right-0 top-0 h-24 w-24 rounded-full bg-or/10 blur-2xl" />
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-xl border border-zinc-200 dark:border-white/10"><Icone nom={m.icone} className="h-5 w-5 text-zinc-500" /></span>
                <div><div className="text-[15px] font-semibold">{m.libelle}</div><div className="flex items-center gap-1 text-[12px] text-zinc-500"><ArrowRight className="h-3 w-3" />{m.place}</div></div>
              </div>
              <Badge ton="actif">À venir</Badge>
            </div>
            <p className="mt-3 text-[13.5px] leading-relaxed text-zinc-600 dark:text-zinc-300">{m.description}</p>
            <div className="mt-4 flex flex-wrap gap-1.5">{m.options_prevues.map((o) => <span key={o} className="rounded-md bg-zinc-100 px-2 py-1 text-[12px] text-zinc-600 dark:bg-white/[.06] dark:text-zinc-300">{o}</span>)}</div>
          </Carte>
        ))}
      </div>
    </>
  )
}
