import fs from 'node:fs';
import path from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

function androidApkMimePlugin() {
  return {
    name: 'android-apk-mime',
    configureServer(server) {
      server.middlewares.use('/gavisms-gateway.apk', (req, res, next) => {
        const apkPath = path.resolve(process.cwd(), 'public', 'gavisms-gateway.apk');
        if (!fs.existsSync(apkPath)) {
          return next();
        }
        const stat = fs.statSync(apkPath);
        res.setHeader('Content-Type', 'application/vnd.android.package-archive');
        res.setHeader('Content-Disposition', 'attachment; filename="gavisms-gateway.apk"');
        res.setHeader('Content-Length', stat.size);
        res.setHeader('X-Content-Type-Options', 'nosniff');
        fs.createReadStream(apkPath).pipe(res);
      });
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const backendPort = env.VITE_BACKEND_PORT || '8003';
  const proxyTarget = env.VITE_API_PROXY_TARGET || `http://127.0.0.1:${backendPort}`;

  return {
    plugins: [react(), androidApkMimePlugin()],
    server: {
      host: true,
      port: 5174,
      strictPort: true,
      cors: true,
      proxy: {
        '/api': {
          target: proxyTarget,
          changeOrigin: true,
        },
        '/health': {
          target: proxyTarget,
          changeOrigin: true,
        },
        '/message': {
          target: proxyTarget,
          changeOrigin: true,
        },
        '/3rdparty': {
          target: proxyTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
