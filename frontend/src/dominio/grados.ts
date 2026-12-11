// Escala oficial de daño: única fuente de verdad del grado en el frontend.
// Replica backend/clasificacion.py (el servidor también lo calcula y valida).
//
// Límites continuos, sin huecos aunque el porcentaje tenga decimales:
//   Jitomate (Grado 0 a 5): = 0 → 0 · (0, 10] → 1 · (10, 25] → 2 · (25, 50] → 3 · (50, 75] → 4 · (75, 100] → 5
//   Aguacate (Grado 0 a 4): = 0 → 0 · (0, 25] → 1 · (25, 50] → 2 · (50, 75] → 3 · (75, 100] → 4
// El porcentaje se acota a [0, 100] y se redondea a 2 decimales (la precisión que se guarda y se muestra).

export type Fruto = 'jitomate' | 'aguacate'

const LIMITES: Record<Fruto, number[]> = {
  jitomate: [10, 25, 50, 75],
  aguacate: [25, 50, 75],
}

export const GRADO_MAXIMO: Record<Fruto, number> = { jitomate: 5, aguacate: 4 }
export const GRADO_MAXIMO_GLOBAL = 5

export function normalizarPorcentaje(porcentaje: number): number {
  if (!Number.isFinite(porcentaje)) return 0
  return Math.floor(Math.min(100, Math.max(0, porcentaje)) * 100 + 0.5) / 100
}

export function clasificarGrado(porcentaje: number, fruto: Fruto = 'jitomate'): number {
  const valor = normalizarPorcentaje(porcentaje)
  if (valor === 0) return 0
  const limites = LIMITES[fruto] ?? LIMITES.jitomate
  const indice = limites.findIndex((limite) => valor <= limite)
  return indice === -1 ? limites.length + 1 : indice + 1
}

// Grados que se pueden elegir según el fruto ("todos" muestra del 0 al 5)
export function gradosDisponibles(fruto: Fruto | 'todos'): number[] {
  const maximo = fruto === 'todos' ? GRADO_MAXIMO_GLOBAL : GRADO_MAXIMO[fruto]
  return Array.from({ length: maximo + 1 }, (_, grado) => grado)
}

export function etiquetaGrado(grado: number): string {
  return `Grado ${grado}`
}

// Rango en texto para tooltips: "11 % – 25 %"
export function rangoGrado(grado: number, fruto: Fruto): string {
  if (grado === 0) return '0 %'
  const limites = [0, ...LIMITES[fruto], 100]
  const desde = limites[grado - 1]
  return `${desde === 0 ? '> 0' : `> ${desde}`} % – ${limites[grado]} %`
}

// Tono de color 0 (sin daño) a 5 (máximo): el grado más alto de cada fruto siempre es el más intenso
export function tonoGrado(grado: number, fruto: Fruto): number {
  if (grado <= 0) return 0
  const maximo = GRADO_MAXIMO[fruto]
  return Math.min(5, Math.round(1 + (grado - 1) * (4 / (maximo - 1))))
}

// Rango legible para la escala visual: "0 %", "1 % – 10 %", "11 % – 25 %", …
export function rangoGradoCorto(grado: number, fruto: Fruto): string {
  if (grado <= 0) return '0 %'
  const limites = [0, ...LIMITES[fruto], 100]
  return `${limites[grado - 1] + 1} % – ${limites[grado]} %`
}
