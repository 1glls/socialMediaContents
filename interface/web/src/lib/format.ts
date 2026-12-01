export function duree(s: number | null | undefined, court = false): string {
  if (s == null || !isFinite(s)) return '—'
  s = Math.max(0, Math.round(s))
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60
  if (h) return court ? `${h} h ${String(m).padStart(2, '0')}` : `${h} h ${String(m).padStart(2, '0')} min`
  if (m) return court ? `${m} min` : `${m} min ${String(sec).padStart(2, '0')} s`
  return `${sec} s`
}

export const horloge = (s: number) => {
  s = Math.max(0, Math.round(s))
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60
  return (h ? `${h}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(sec).padStart(2, '0')}`
}

export const nombre = (n: number | null | undefined) => (n ?? 0).toLocaleString('fr-BE')

export const compact = (n: number) =>
  n >= 1e6 ? `${(n / 1e6).toLocaleString('fr-BE', { maximumFractionDigits: 1 })} M`
  : n >= 1e3 ? `${(n / 1e3).toLocaleString('fr-BE', { maximumFractionDigits: 1 })} k` : String(n)

/** Charge processeur : moyenne sur 1 min / nombre de cœurs logiques, en % (plafonné à 100). */
export const chargeCpu = (charge: number[] | undefined, coeurs: number) =>
  Math.min(100, Math.round(100 * (charge?.[0] ?? 0) / Math.max(1, coeurs)))

export const go = (mo: number) => `${(mo / 1024).toLocaleString('fr-BE', { maximumFractionDigits: 1 })} Go`

export function date(iso: string | null | undefined, avecHeure = false): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return iso
  return d.toLocaleDateString('fr-BE', { day: 'numeric', month: 'short', year: 'numeric',
    ...(avecHeure ? { hour: '2-digit', minute: '2-digit' } : {}) })
}

export const heureDe = (t: number | null | undefined) =>
  t ? new Date(t * 1000).toLocaleTimeString('fr-BE', { hour: '2-digit', minute: '2-digit' }) : '—'

export const depuis = (t: number | null | undefined) => {
  if (!t) return ''
  const s = Date.now() / 1000 - t
  if (s < 60) return "à l'instant"
  if (s < 3600) return `il y a ${Math.round(s / 60)} min`
  if (s < 86400) return `il y a ${Math.round(s / 3600)} h`
  return `il y a ${Math.round(s / 86400)} j`
}

/** Statut YouTube lu en retour (privacyStatus) : privé avec date à venir = planifié. */
export function etatYoutube(etat: string | null | undefined, publishAt?: string | null): string {
  if (!etat) return 'statut inconnu'
  if (etat === 'private' && publishAt && new Date(publishAt) > new Date()) return 'planifié'
  return ({ public: 'public', private: 'privé', unlisted: 'non répertorié' } as Record<string, string>)[etat] ?? etat
}
