import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  define: { __DEMO_CHOICES__: '[]' },
  test: {
    environment: 'node',
    include: ['tests/{unit,contract}/**/*.spec.ts'],
    restoreMocks: true,
    unstubGlobals: true
  }
})
