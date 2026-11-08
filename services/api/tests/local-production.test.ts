import {execFileSync} from 'node:child_process';
import {expect,it,vi} from 'vitest';
import {migrationDatabaseUrl,validateProductionEnvironment} from '../../../scripts/local-production.js';

vi.mock('node:child_process',()=>({execFileSync:vi.fn()}));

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

it('loads migration credentials from keyring without changing runtime credentials',()=>{
  const owner=env.DATABASE_URL.replace('fixture:fixture@','migration:synthetic@');
  vi.mocked(execFileSync).mockReturnValue(owner);
  expect(migrationDatabaseUrl(env)).toBe(owner);
  expect(env.DATABASE_URL).toContain('fixture:fixture@');
  expect(execFileSync).toHaveBeenCalledWith(expect.stringContaining('.venv/'),expect.arrayContaining(['-c']),
    expect.objectContaining({stdio:['ignore','pipe','ignore']}));
});

it('fails closed for unavailable, empty, insecure or different-target migration credentials',()=>{
  for(const value of ['',env.DATABASE_URL.replace('verify-full','disable'),
    env.DATABASE_URL.replace('synthetic.neon.tech','other.neon.tech'),
    env.DATABASE_URL.replace('/app?','/other?')]) {
    vi.mocked(execFileSync).mockReturnValue(value);
    expect(()=>migrationDatabaseUrl(env)).toThrow();
  }
  vi.mocked(execFileSync).mockImplementation(()=>{throw new Error('keyring_unavailable');});
  expect(()=>migrationDatabaseUrl(env)).toThrow('keyring_unavailable');
});
