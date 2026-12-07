import '@backstage/cli/asset-types';
// Phải đứng trước './App': xem insecureContextPolyfill.ts (EC2 lab chạy HTTP trên IP).
import './insecureContextPolyfill';
import ReactDOM from 'react-dom/client';
import App from './App';
import '@backstage/ui/css/styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(<App />);
