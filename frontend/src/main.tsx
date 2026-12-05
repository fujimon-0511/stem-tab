import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createGateway } from './di/container'
import { App } from './presentation/App'
import { GatewayProvider } from './presentation/gatewayContext'
import './presentation/styles.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <GatewayProvider gateway={createGateway()}>
      <App />
    </GatewayProvider>
  </StrictMode>,
)
