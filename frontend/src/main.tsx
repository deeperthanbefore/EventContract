import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { WalletProvider } from './contexts/WalletContext'
import { PositionProvider } from './contexts/PositionContext'

createRoot(document.getElementById('root')!).render(
  <WalletProvider>
    <PositionProvider>
      <App />
    </PositionProvider>
  </WalletProvider>,
)
