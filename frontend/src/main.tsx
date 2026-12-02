import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import App from './App'
import { initAuth } from './auth'
import './App.css'

const root = createRoot(document.getElementById('root')!)

// Log in first (redirects to Keycloak if needed), then render the app.
initAuth().then(
  () =>
    root.render(
      <StrictMode>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </StrictMode>,
    ),
  (error) => root.render(<p className="error">Login failed: {String(error)}</p>),
)
