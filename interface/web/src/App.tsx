import clsx from 'clsx'
import { Activity, LayoutDashboard, Moon, Plus, Puzzle, Settings2, Sun, UploadCloud } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { api, FluxContexte, useFlux, useFluxSource } from './lib/api'
import { duree } from './lib/format'
import Connexion from './pages/Connexion'
import Dashboard from './pages/Dashboard'
import Modules from './pages/Modules'
import Nouveau from './pages/Nouveau'
import Publication from './pages/Publication'
import Reglages from './pages/Reglages'
import Suivi from './pages/Suivi'
import Video from './pages/Video'

const NAV = [
  { a: '/', l: 'Tableau de bord', i: LayoutDashboard },
  { a: '/nouveau', l: 'Nouveau', i: Plus },
  { a: '/suivi', l: 'Suivi', i: Activity },
  { a: '/publication', l: 'Publication', i: UploadCloud },
  { a: '/modules', l: 'Modules', i: Puzzle },
  { a: '/reglages', l: 'Réglages', i: Settings2 },
]

function Theme() {
  const [sombre, setSombre] = useState(() => document.documentElement.classList.contains('dark'))
  useEffect(() => {
    document.documentElement.classList.toggle('dark', sombre)
    localStorage.setItem('theme', sombre ? 'sombre' : 'clair')
  }, [sombre])
  return (
    <button onClick={() => setSombre(!sombre)} title={sombre ? 'Thème clair' : 'Thème sombre'}
      className="grid h-9 w-9 place-items-center rounded-lg text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-white/[.06] dark:hover:text-white">
      {sombre ? <Sun className="h-[18px] w-[18px]" strokeWidth={1.75} /> : <Moon className="h-[18px] w-[18px]" strokeWidth={1.75} />}
    </button>
  )
}

/** PC joignable ou non (flux en direct reçu depuis moins de 10 s). */
function EnLigne() {
  const { flux, connecte } = useFlux()
  const [maintenant, setMaintenant] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setMaintenant(Date.now()), 2000); return () => clearInterval(t) }, [])
  const vivant = connecte && !!flux && maintenant / 1000 - flux.t < 10
  return (
    <span title={vivant ? `PC « ${flux!.systeme.reseau?.nom ?? ''} » joignable` : 'Le PC ne répond pas : éteint, en veille ou hors réseau'}
      className={clsx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-medium',
        vivant ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : 'bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-300')}>
      <span className={clsx('h-2 w-2 rounded-full', vivant ? 'bg-emerald-500 pulse-doux' : 'bg-red-500')} />
      {vivant ? 'PC en ligne' : 'PC hors ligne'}
    </span>
  )
}

function HorsLigne() {
  return (
    <div className="grid min-h-screen place-items-center px-6 text-center">
      <div className="max-w-sm">
        <div className="mx-auto mb-5 grid h-12 w-12 place-items-center rounded-xl bg-red-50 dark:bg-red-500/10"><span className="h-3 w-3 rounded-full bg-red-500" /></div>
        <h1 className="text-[20px] font-semibold">PC hors ligne</h1>
        <p className="mt-2 text-[14px] text-zinc-500">Le PC ne répond pas : il est éteint, en veille, ou ce téléphone n’est pas sur le même réseau (Wi-Fi de la maison ou Tailscale).</p>
        <button onClick={() => location.reload()} className="mt-6 h-10 rounded-lg bg-zinc-900 px-5 text-[14px] font-medium text-[#FBF1DC]">Réessayer</button>
      </div>
    </div>
  )
}

/** Petit indicateur du traitement en cours, visible sur toutes les pages. */
function EnCours() {
  const { flux, connecte } = useFlux()
  const t = flux?.taches.find((x) => x.etat === 'en_cours')
  const ext = flux?.actives?.[0]
  const brut = flux?.externes?.[0]
  if (!connecte) return <span className="text-[12.5px] text-zinc-400">Connexion au serveur…</span>
  if (!t && !ext && brut) return (
    <NavLink to="/suivi" className="flex min-w-0 items-center gap-3 rounded-lg px-2 py-1 hover:bg-zinc-100 dark:hover:bg-white/[.05]">
      <span className="h-2 w-2 shrink-0 rounded-full bg-or pulse-doux" />
      <span className="min-w-0 truncate text-[13px] font-medium">{brut.video || 'Calcul'} · en ligne de commande</span>
      {brut.debut && <span className="hidden text-[12.5px] tabular-nums text-zinc-500 sm:inline">depuis {duree(Date.now() / 1000 - brut.debut, true)}</span>}
    </NavLink>
  )
  if (!t && !ext) return <span className="hidden text-[12.5px] text-zinc-400 sm:inline">Aucun calcul en cours</span>
  const pct = t ? t.pourcentage : ext!.pourcentage
  const ex = t ? t.executions[t.executions.length - 1] : ext
  return (
    <NavLink to="/suivi" className="flex min-w-0 items-center gap-3 rounded-lg px-2 py-1 hover:bg-zinc-100 dark:hover:bg-white/[.05]">
      <span className="h-2 w-2 shrink-0 rounded-full bg-or pulse-doux" />
      <span className="min-w-0 truncate text-[13px] font-medium">{t ? t.titre : ext!.video} · {ex?.etapes.find((e) => e.etat === 'en_cours')?.libelle ?? 'démarrage'}</span>
      <span className="hidden w-36 sm:block"><span className="block h-2.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-white/10"><span className="barre-active block h-full rounded-full shadow-[0_0_10px_rgba(217,138,43,.5)] transition-all duration-700" style={{ width: `${Math.max(3, pct)}%` }} /></span></span>
      <span className="text-[12.5px] tabular-nums text-zinc-500">{Math.round(pct)} %{ex?.reste_s ? ` · ${duree(ex.reste_s, true)}` : ''}</span>
    </NavLink>
  )
}

export default function App() {
  const source = useFluxSource()
  const [acces, setAcces] = useState<'?' | 'ok' | 'non' | 'horsligne'>('?')
  const loc = useLocation()
  useEffect(() => {
    api('/api/moi').then(() => setAcces('ok')).catch((e) => setAcces(e?.statut === 401 ? 'non' : 'horsligne'))
    const f = () => setAcces('non')
    window.addEventListener('acces-requis', f)
    return () => window.removeEventListener('acces-requis', f)
  }, [])
  useEffect(() => { window.scrollTo(0, 0) }, [loc.pathname])

  if (acces === '?') return null
  if (acces === 'non') return <Connexion onOk={() => { setAcces('ok'); location.reload() }} />
  if (acces === 'horsligne') return <HorsLigne />

  return (
    <FluxContexte.Provider value={source}>
      <div className="min-h-screen lg:pl-[248px]">
        {/* barre latérale */}
        <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] flex-col border-r border-zinc-200/80 bg-white/80 px-4 py-5 backdrop-blur dark:border-white/[.06] dark:bg-[#17130F]/90 lg:flex">
          <div className="flex items-center gap-2.5 px-2">
            <div className="grid h-8 w-8 place-items-center rounded-[9px] bg-gradient-to-br from-[#2E241B] to-[#14100C] ring-1 ring-or/30">
              <svg viewBox="0 0 24 24" className="h-4 w-4"><path d="M8 5.5l11 6.5-11 6.5z" fill="#F2C46D" /></svg>
            </div>
            <div className="leading-tight">
              <div className="text-[14.5px] font-semibold tracking-[-0.01em]">Studio</div>
              <div className="text-[11.5px] text-zinc-500">CMCI Belgique</div>
            </div>
          </div>
          <nav className="mt-8 flex flex-col gap-0.5">
            {NAV.map(({ a, l, i: I }) => (
              <NavLink key={a} to={a} end={a === '/'}
                className={({ isActive }) => clsx('group flex items-center gap-3 rounded-lg px-3 py-2 text-[14px] font-medium transition-colors',
                  isActive ? 'bg-gradient-to-r from-or-pale to-transparent text-zinc-900 shadow-[inset_2px_0_0_#D98A2B] dark:from-or/15 dark:text-white' : 'text-zinc-500 hover:bg-zinc-50 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-white/[.04] dark:hover:text-zinc-100')}>
                {({ isActive }) => <><I className={clsx('h-[18px] w-[18px]', isActive && 'text-or-fonce dark:text-or')} strokeWidth={1.75} />{l}</>}
              </NavLink>
            ))}
          </nav>
          <div className="mt-auto rounded-xl border border-zinc-200/80 p-3 text-[12px] leading-relaxed text-zinc-500 dark:border-white/[.06] dark:text-zinc-400">
            Un seul calcul lourd à la fois : les traitements suivants attendent leur tour.
          </div>
        </aside>

        {/* barre du haut */}
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-zinc-200/80 bg-[#F7F3EC]/80 px-4 backdrop-blur-md dark:border-white/[.06] dark:bg-[#14100C]/80 sm:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <div className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-zinc-900 lg:hidden"><svg viewBox="0 0 24 24" className="h-3.5 w-3.5"><path d="M8 5.5l11 6.5-11 6.5z" fill="#F2C46D" /></svg></div>
            <EnCours />
          </div>
          <div className="flex items-center gap-2"><EnLigne /><Theme /></div>
        </header>

        <main className="mx-auto max-w-[1240px] px-4 pb-28 pt-8 sm:px-8 lg:pb-16">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/nouveau" element={<Nouveau />} />
            <Route path="/suivi" element={<Suivi />} />
            <Route path="/publication" element={<Publication />} />
            <Route path="/modules" element={<Modules />} />
            <Route path="/reglages" element={<Reglages />} />
            <Route path="/videos/:id" element={<Video />} />
            <Route path="*" element={<Dashboard />} />
          </Routes>
        </main>

        {/* navigation du téléphone */}
        <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-6 border-t border-zinc-200/80 bg-white/90 pb-[env(safe-area-inset-bottom)] backdrop-blur dark:border-white/[.06] dark:bg-[#17130F]/90 lg:hidden">
          {NAV.map(({ a, l, i: I }) => (
            <NavLink key={a} to={a} end={a === '/'}
              className={({ isActive }) => clsx('flex flex-col items-center gap-1 py-2.5 text-[10.5px] font-medium',
                isActive ? 'text-or-fonce dark:text-or' : 'text-zinc-400')}>
              <I className="h-5 w-5" strokeWidth={1.75} />{l.split(' ')[0]}
            </NavLink>
          ))}
        </nav>
      </div>
    </FluxContexte.Provider>
  )
}
