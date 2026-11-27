import '@fontsource-variable/roboto'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { CssBaseline, ThemeProvider, createTheme } from '@mui/material'
import App from './App'
import { AuthProvider } from './auth/AuthProvider'

const tema = createTheme({
  // La misma fuente que App.css, para que los componentes de MUI (y CssBaseline en <body>) usen Roboto
  typography: { fontFamily: '"Roboto Variable", Roboto, "Segoe UI", Arial, sans-serif' },
  palette: {
    primary: { main: '#2E7D32' },
    error: { main: '#C62828' },
    background: { default: '#edf1ef' },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider theme={tema}>
      <CssBaseline />
      <AuthProvider>
        <App />
      </AuthProvider>
    </ThemeProvider>
  </StrictMode>,
)