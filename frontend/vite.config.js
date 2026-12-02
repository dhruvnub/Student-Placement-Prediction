import { defineConfig } from 'vite';
import { viteSingleFile } from 'vite-plugin-singlefile';

const api = process.env.PLACEMENT_API_URL ?? 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [viteSingleFile()],
  server: {
    proxy: Object.fromEntries(
      ['/health', '/model/info', '/predict', '/docs', '/openapi.json'].map(path => [path, api]),
    ),
  },
  build: {
    license: true,
    rolldownOptions: {
      onLog(level, log, defaultHandler) {
        // This is a client-only bundle. Motion's server boundary markers have no runtime effect here.
        if (log.code === 'MODULE_LEVEL_DIRECTIVE' && log.id?.includes('framer-motion')) return;
        defaultHandler(level, log);
      },
    },
  },
});
