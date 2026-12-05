import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import type { Flux } from './types'

export class ErreurApi extends Error {
  statut: number
  constructor(statut: number, message: string) { super(message); this.statut = statut }
}

export async function api<T>(chemin: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...reste } = init ?? {}
  const r = await fetch(chemin, {
    credentials: 'same-origin', ...reste,
    headers: { ...(json !== undefined ? { 'Content-Type': 'application/json' } : {}), ...(reste.headers ?? {}) },
    body: json !== undefined ? JSON.stringify(json) : reste.body,
  })
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail ?? msg } catch { /* réponse sans JSON */ }
    if (r.status === 401) window.dispatchEvent(new Event('acces-requis'))
    throw new ErreurApi(r.status, msg)
  }
  return r.json() as Promise<T>
}

/** Relance un traitement en échec ou arrêté (reprend à la commande qui a échoué) ; affiche l'erreur éventuelle. */
export async function reessayer(id: string) {
  try { await api(`/api/taches/${id}/reessayer`, { method: 'POST' }) }
  catch (e) { alert(e instanceof Error ? e.message : String(e)) }
}

export const fichier = (chemin: string) => `/api/fichier?chemin=${encodeURIComponent(chemin)}`

/** Données chargées une fois (et rechargeables) : { donnees, erreur, charge, recharger }. */
export function useApi<T>(chemin: string | null, intervalle?: number) {
  const [donnees, setDonnees] = useState<T | null>(null)
  const [erreur, setErreur] = useState<string>('')
  const [charge, setCharge] = useState(true)
  const recharger = useCallback(async () => {
    if (!chemin) return
    try { setDonnees(await api<T>(chemin)); setErreur('') }
    catch (e) { setErreur((e as Error).message) }
    finally { setCharge(false) }
  }, [chemin])
  useEffect(() => {
    recharger()
    if (!intervalle) return
    const id = setInterval(recharger, intervalle)
    return () => clearInterval(id)
  }, [recharger, intervalle])
  return { donnees, erreur, charge, recharger }
}

/** Flux en direct (SSE /api/flux) : traitements, exécutions actives, état de la machine, toutes les 2 s. */
export function useFluxSource() {
  const [flux, setFlux] = useState<Flux | null>(null)
  const [connecte, setConnecte] = useState(false)
  const essais = useRef(0)
  useEffect(() => {
    let es: EventSource | null = null
    let minuterie: ReturnType<typeof setTimeout>
    const ouvrir = () => {
      es = new EventSource('/api/flux')
      es.onmessage = (e) => { setFlux(JSON.parse(e.data)); setConnecte(true); essais.current = 0 }
      es.onerror = () => {
        setConnecte(false); es?.close()
        minuterie = setTimeout(ouvrir, Math.min(15000, 1000 * 2 ** essais.current++))
      }
    }
    ouvrir()
    return () => { es?.close(); clearTimeout(minuterie) }
  }, [])
  return { flux, connecte }
}

export const FluxContexte = createContext<{ flux: Flux | null; connecte: boolean }>({ flux: null, connecte: false })
export const useFlux = () => useContext(FluxContexte)
