import clsx from 'clsx'
import {
  Brain, Captions, ChartLine, Clapperboard, FileText, Film, Layers, ListTree, PenLine, ScanEye, Scissors, Share2,
  Smartphone, SpellCheck, Upload, type LucideIcon,
} from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

export const ICONES: Record<string, LucideIcon> = {
  'file-text': FileText, 'list-tree': ListTree, film: Film, scissors: Scissors, 'pen-line': PenLine, captions: Captions,
  clapperboard: Clapperboard, upload: Upload, smartphone: Smartphone, brain: Brain, 'spell-check': SpellCheck,
  'scan-eye': ScanEye, layers: Layers, 'share-2': Share2, 'chart-line': ChartLine,
}
export function Icone({ nom, className }: { nom: string; className?: string }) {
  const I = ICONES[nom] ?? FileText
  return <I className={className} strokeWidth={1.75} />
}

export function Carte({ children, className, ...p }: { children: ReactNode; className?: string } & React.HTMLAttributes<HTMLDivElement>) {
  return <div className={clsx('carte', className)} {...p}>{children}</div>
}

export function EnTete({ titre, sous, actions }: { titre: ReactNode; sous?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="halo -mx-4 -mt-8 mb-7 flex flex-wrap items-end justify-between gap-4 px-4 pb-1 pt-8 sm:-mx-8 sm:px-8">
      <div>
        {typeof titre === 'string' ? <h1 className="text-[26px] font-semibold tracking-[-0.02em]">{titre}</h1> : titre}
        {sous && <p className="mt-1 text-[14px] text-zinc-500 dark:text-zinc-400">{sous}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

type Variante = 'principal' | 'secondaire' | 'fantome' | 'danger'
export function Bouton({ variante = 'secondaire', taille = 'md', className, children, ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variante?: Variante; taille?: 'sm' | 'md' }) {
  return (
    <button
      className={clsx(
        'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-all duration-150 disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-or/60',
        taille === 'sm' ? 'h-8 px-3 text-[13px]' : 'h-10 px-4 text-[14px]',
        variante === 'principal' && 'bg-gradient-to-b from-[#2E241B] to-[#1E1812] text-[#FBF1DC] shadow-[0_1px_2px_rgba(0,0,0,.2),inset_0_1px_0_rgba(255,255,255,.08)] ring-1 ring-[#F2C46D]/25 hover:ring-[#F2C46D]/60 dark:from-[#F2C46D] dark:to-[#E0A64A] dark:text-zinc-950 dark:ring-0',
        variante === 'secondaire' && 'border border-zinc-200 bg-white text-zinc-800 hover:bg-zinc-50 dark:border-white/10 dark:bg-white/[.04] dark:text-zinc-100 dark:hover:bg-white/[.08]',
        variante === 'fantome' && 'text-zinc-600 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-white/[.06]',
        variante === 'danger' && 'border border-red-200 bg-white text-red-600 hover:bg-red-50 dark:border-red-500/30 dark:bg-transparent dark:text-red-400 dark:hover:bg-red-500/10',
        className)}
      {...p}>
      {children}
    </button>
  )
}

const TONS = {
  neutre: 'bg-zinc-100 text-zinc-600 dark:bg-white/[.07] dark:text-zinc-300',
  ok: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300',
  attention: 'bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300',
  erreur: 'bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-300',
  actif: 'bg-or-pale text-or-fonce dark:bg-or/15 dark:text-or',
  info: 'bg-sky-50 text-sky-700 dark:bg-sky-500/10 dark:text-sky-300',
}
export type Ton = keyof typeof TONS
export function Badge({ ton = 'neutre', children, className, point }: { ton?: Ton; children: ReactNode; className?: string; point?: boolean }) {
  return (
    <span className={clsx('inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-[12px] font-medium', TONS[ton], className)}>
      {point && <span className={clsx('h-1.5 w-1.5 rounded-full bg-current', ton === 'actif' && 'pulse-doux')} />}
      {children}
    </span>
  )
}

export function Barre({ valeur, active, taille = 'md', ton = 'or' }: { valeur: number; active?: boolean; taille?: 'sm' | 'md' | 'lg'; ton?: 'or' | 'ok' | 'erreur' | 'neutre' }) {
  const v = Math.max(0, Math.min(100, valeur || 0))
  return (
    <div className={clsx('w-full overflow-hidden rounded-full bg-zinc-200/70 ring-1 ring-inset ring-zinc-300/40 dark:bg-white/[.07] dark:ring-white/[.04]',
      taille === 'sm' ? 'h-2' : taille === 'lg' ? 'h-4' : 'h-3')}>
      <div
        className={clsx('h-full rounded-full transition-[width] duration-700 ease-out', active && ton === 'or' && 'barre-active shadow-[0_0_14px_rgba(217,138,43,.55)]',
          ton === 'or' && !active && 'bg-gradient-to-r from-ambre to-or',
          ton === 'ok' && 'bg-emerald-500', ton === 'erreur' && 'bg-red-500', ton === 'neutre' && 'bg-zinc-400')}
        style={{ width: `${v}%` }} />
    </div>
  )
}

export function Tuile({ libelle, valeur, sous, icone: I }: { libelle: string; valeur: ReactNode; sous?: ReactNode; icone?: LucideIcon }) {
  return (
    <Carte className="p-5">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-medium text-zinc-500 dark:text-zinc-400">{libelle}</span>
        {I && <span className="grid h-8 w-8 place-items-center rounded-lg bg-or-pale text-or-fonce dark:bg-or/10 dark:text-or"><I className="h-4 w-4" strokeWidth={1.75} /></span>}
      </div>
      <div className="mt-3 text-[28px] font-semibold leading-none tracking-[-0.02em] tabular-nums">{valeur}</div>
      {sous && <div className="mt-2 text-[12.5px] text-zinc-500 dark:text-zinc-400">{sous}</div>}
    </Carte>
  )
}

export function Interrupteur({ actif, onChange, disabled }: { actif: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={actif} disabled={disabled} onClick={() => onChange(!actif)}
      className={clsx('relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors disabled:opacity-40',
        actif ? 'bg-zinc-900 dark:bg-or' : 'bg-zinc-200 dark:bg-white/15')}>
      <span className={clsx('inline-block h-5 w-5 rounded-full bg-white shadow transition-transform', actif ? 'translate-x-[22px]' : 'translate-x-0.5')} />
    </button>
  )
}

export function Segmente<T extends string>({ valeur, choix, onChange }: { valeur: T; choix: { v: T; l: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex flex-wrap rounded-lg bg-zinc-100 p-1 dark:bg-white/[.06]">
      {choix.map((c) => (
        <button key={c.v} type="button" onClick={() => onChange(c.v)}
          className={clsx('rounded-md px-3 py-1.5 text-[13px] font-medium transition-all',
            valeur === c.v ? 'bg-white text-zinc-900 shadow-sm dark:bg-white/[.12] dark:text-white' : 'text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200')}>
          {c.l}
        </button>
      ))}
    </div>
  )
}

export function Jauge({ valeur, libelle, sous, ton }: { valeur: number; libelle: string; sous?: string; ton?: 'ok' | 'attention' | 'erreur' }) {
  const v = Math.max(0, Math.min(100, valeur || 0))
  const t = ton ?? (v > 90 ? 'erreur' : v > 75 ? 'attention' : 'ok')
  const r = 22, c = 2 * Math.PI * r
  return (
    <div className="flex items-center gap-3">
      <svg width="56" height="56" viewBox="0 0 56 56" className="-rotate-90">
        <circle cx="28" cy="28" r={r} fill="none" strokeWidth="5" className="stroke-zinc-100 dark:stroke-white/[.07]" />
        <circle cx="28" cy="28" r={r} fill="none" strokeWidth="5" strokeLinecap="round" strokeDasharray={c}
          strokeDashoffset={c * (1 - v / 100)} className={clsx('transition-[stroke-dashoffset] duration-700',
            t === 'ok' && 'stroke-emerald-500', t === 'attention' && 'stroke-amber-500', t === 'erreur' && 'stroke-red-500')} />
      </svg>
      <div className="min-w-0">
        <div className="text-[13px] font-medium">{libelle}</div>
        <div className="text-[12.5px] tabular-nums text-zinc-500 dark:text-zinc-400">{sous ?? `${Math.round(v)} %`}</div>
      </div>
    </div>
  )
}

export function Vide({ titre, texte, action }: { titre: string; texte?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-[var(--radius-carte)] border border-dashed border-zinc-200 px-6 py-14 text-center dark:border-white/10">
      <div className="text-[15px] font-medium">{titre}</div>
      {texte && <p className="mt-1 max-w-md text-[13.5px] text-zinc-500 dark:text-zinc-400">{texte}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function Chargement({ texte = 'Chargement…' }: { texte?: string }) {
  return <div className="flex items-center gap-3 py-10 text-[14px] text-zinc-500"><span className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-700 dark:border-white/20 dark:border-t-white" />{texte}</div>
}

export function Erreur({ texte }: { texte: string }) {
  return <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-[13.5px] text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">{texte}</div>
}

export function Ligne({ libelle, children }: { libelle: ReactNode; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2 text-[13.5px]">
      <span className="text-zinc-500 dark:text-zinc-400">{libelle}</span>
      <span className="min-w-0 truncate text-right font-medium">{children}</span>
    </div>
  )
}
