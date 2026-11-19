import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      // La app se actualiza sola cuando hay un despliegue nuevo, para no dejar versiones viejas guardadas
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'icons/apple-touch-icon.png'],
      manifest: {
        name: 'Escala · Análisis de frutos',
        short_name: 'Escala',
        description: 'Estima el porcentaje de daño superficial en aguacate y jitomate a partir de fotografías.',
        lang: 'es-MX',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        orientation: 'portrait',
        background_color: '#f3f6f4',
        theme_color: '#103b31',
        categories: ['productivity', 'utilities'],
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // Solo se guarda la parte visual. Las peticiones a la API y a los datos nunca pasan por el caché
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//, /^\/privacidad\.html$/],
        globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
        // heic-to pesa varios MB y solo se usa con fotos HEIF: se descarga cuando hace falta, no al instalar
        globIgnores: ['**/heic-to*', '**/libheif*'],
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
        cleanupOutdatedCaches: true,
      },
    }),
  ],
})
