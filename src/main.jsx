import React from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@fontsource/overpass/600.css'
import '@fontsource/overpass/800.css'
import '@fontsource/atkinson-hyperlegible/400.css'
import '@fontsource/atkinson-hyperlegible/700.css'
import './styles.css'
import App from './App'
import { SessionProvider } from './lib/session'
import { ActionProvider } from './ui/actions'
import ErrorScreen from './ui/ErrorScreen'

const client = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 10_000, retry: (count, error) => count < 2 && !(error.status >= 400 && error.status < 500) },
  },
})

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorScreen>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <SessionProvider>
          <ActionProvider>
            <App />
          </ActionProvider>
        </SessionProvider>
      </BrowserRouter>
    </QueryClientProvider>
    </ErrorScreen>
  </React.StrictMode>,
)
