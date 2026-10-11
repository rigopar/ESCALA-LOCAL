import { useState, type ChangeEvent } from 'react'
import {
  Alert, Box, Button, Card, CardContent, Chip, CircularProgress,
  Container, Stack, ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type Fruto = 'jitomate' | 'aguacate'

type Resultado = {
  porcentaje: number
  nivel: 'sano' | 'leve' | 'moderado' | 'severo'
  imagen_resaltada: string
}

const COLOR_NIVEL = {
  sano: 'success',
  leve: 'info',
  moderado: 'warning',
  severo: 'error',
} as const

export default function App() {
  const [fruto, setFruto] = useState<Fruto>('jitomate')
  const [archivo, setArchivo] = useState<File | null>(null)
  const [vistaPrevia, setVistaPrevia] = useState<string | null>(null)
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cargando, setCargando] = useState(false)

  const seleccionarArchivo = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    if (!f) return
    if (f.size > 10 * 1024 * 1024) {
      setError('La imagen supera el tamaño máximo de 10 MB.')
      return
    }
    setArchivo(f)
    setVistaPrevia(URL.createObjectURL(f))
    setResultado(null)
    setError(null)
  }

  const analizar = async () => {
    if (!archivo) return
    setCargando(true)
    setError(null)

    const datos = new FormData()
    datos.append('fruto', fruto)
    datos.append('imagen', archivo)

    try {
      const res = await fetch(`${API_URL}/api/analizar`, { method: 'POST', body: datos })
      const json = await res.json()
      if (!res.ok) throw new Error(json.detail ?? 'Error al analizar la imagen.')
      setResultado(json)
    } catch (e) {
      // Se conserva la imagen para poder reintentar (RNF-12)
      setError(
        e instanceof TypeError
          ? 'No se pudo conectar con el servidor. Intente de nuevo.'
          : (e as Error).message,
      )
    } finally {
      setCargando(false)
    }
  }

  return (
    <Container maxWidth="md" sx={{ py: 4 }}>
      <Typography variant="h4" fontWeight={700} gutterBottom>
        Escala
      </Typography>
      <Typography color="text.secondary" mb={3}>
        Detección de daño en jitomate y aguacate
      </Typography>

      <Stack spacing={3}>
        {/* 1. Tipo de fruto (RF-09) */}
        <ToggleButtonGroup
          exclusive
          fullWidth
          color="primary"
          value={fruto}
          onChange={(_, valor) => valor && setFruto(valor)}
        >
          <ToggleButton value="jitomate">🍅 Jitomate</ToggleButton>
          <ToggleButton value="aguacate">🥑 Aguacate</ToggleButton>
        </ToggleButtonGroup>

        {/* 2. Tomar foto o importar imagen (RF-05, RF-06) */}
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <Button variant="outlined" component="label" size="large" fullWidth>
            📷 Tomar foto
            <input hidden type="file" accept="image/*" capture="environment" onChange={seleccionarArchivo} />
          </Button>
          <Button variant="outlined" component="label" size="large" fullWidth>
            🖼️ Importar imagen
            <input hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={seleccionarArchivo} />
          </Button>
        </Stack>

        {/* 3. Vista previa */}
        {vistaPrevia && !resultado && (
          <Box
            component="img"
            src={vistaPrevia}
            alt="Vista previa del fruto"
            sx={{ width: '100%', maxHeight: 400, objectFit: 'contain', borderRadius: 2 }}
          />
        )}

        <Button
          variant="contained"
          size="large"
          disabled={!archivo || cargando}
          onClick={analizar}
          startIcon={cargando ? <CircularProgress size={20} color="inherit" /> : null}
        >
          {cargando ? 'Analizando…' : 'Analizar'}
        </Button>

        {/* Mensajes de error (RF-14, RNF-12) */}
        {error && <Alert severity="error">{error}</Alert>}

        {/* 4. Resultado (RF-13) */}
        {resultado && vistaPrevia && (
          <Card>
            <CardContent>
              <Stack direction="row" spacing={2} alignItems="center" mb={2}>
                <Typography variant="h3" fontWeight={700}>
                  {resultado.porcentaje.toFixed(2)} %
                </Typography>
                <Chip
                  label={resultado.nivel.toUpperCase()}
                  color={COLOR_NIVEL[resultado.nivel]}
                  sx={{ fontWeight: 700 }}
                />
              </Stack>
              <Typography color="text.secondary" mb={2}>
                Porcentaje de daño superficial del {fruto}
              </Typography>

              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
                <Box flex={1}>
                  <Typography variant="subtitle2" gutterBottom>Imagen original</Typography>
                  <Box component="img" src={vistaPrevia} alt="Fruto original" sx={{ width: '100%', borderRadius: 2 }} />
                </Box>
                <Box flex={1}>
                  <Typography variant="subtitle2" gutterBottom>Zonas dañadas (rojo)</Typography>
                  <Box component="img" src={resultado.imagen_resaltada} alt="Fruto con zonas dañadas resaltadas" sx={{ width: '100%', borderRadius: 2 }} />
                </Box>
              </Stack>
            </CardContent>
          </Card>
        )}
      </Stack>
    </Container>
  )
}