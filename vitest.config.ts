import {defineConfig} from 'vitest/config';

// Integration suites share one dedicated database and reset synthetic fixtures.
export default defineConfig({envDir:false,test:{fileParallelism:false}});
