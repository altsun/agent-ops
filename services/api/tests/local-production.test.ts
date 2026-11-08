import {expect,it} from 'vitest';
import {validateProductionEnvironment} from '../../../scripts/local-production.js';

// Synthetic configuration only; no database connection or user configuration.
const env={ENVIRONMENT:'production',
  DATABASE_URL:'postgresql://fixture:fixture@synthetic.neon.tech/app?sslmode=verify-full'};
it('requires production, verified Neon TLS and a non-test database',()=>{
  expect(()=>validateProductionEnvironment(env)).not.toThrow();
  for(const change of [
    {ENVIRONMENT:'test'}, {DATABASE_URL:undefined},
    {DATABASE_URL:env.DATABASE_URL.replace('verify-full','disable')},
    {DATABASE_URL:env.DATABASE_URL.replace('/app?','/app_test?')},
    {DATABASE_URL:env.DATABASE_URL.replace('synthetic.neon.tech','localhost')}
  ]) expect(()=>validateProductionEnvironment({...env,...change})).toThrow();
});
