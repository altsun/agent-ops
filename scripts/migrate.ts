import {readFile, readdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import pg from 'pg';

export async function migrate(pool: pg.Pool): Promise<void> {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    await client.query("SELECT pg_advisory_xact_lock(91827641)");
    await client.query(`CREATE TABLE IF NOT EXISTS schema_migrations(
      version text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())`);
    for (const file of (await readdir('db/migrations')).filter(x=>x.endsWith('.sql')).sort()) {
      const sql = await readFile(`db/migrations/${file}`, 'utf8');
      const hash = createHash('sha256').update(sql).digest('hex');
      const old = await client.query('SELECT checksum FROM schema_migrations WHERE version=$1',[file]);
      if (old.rows.length) {
        if (old.rows[0].checksum !== hash) throw new Error('migration_checksum_mismatch');
      } else {
        await client.query(sql);
        await client.query('INSERT INTO schema_migrations(version,checksum) VALUES($1,$2)',[file,hash]);
      }
    }
    await client.query('COMMIT');
  } catch (error) {
    await client.query('ROLLBACK'); throw error;
  } finally { client.release(); }
}
if (process.argv[1]?.replaceAll('\\','/').endsWith('/scripts/migrate.ts')) {
  if (!process.env.DATABASE_URL) throw new Error('DATABASE_URL required');
  const pool = new pg.Pool({connectionString:process.env.DATABASE_URL});
  try { await migrate(pool); console.log('Migrations applied and checksums verified'); }
  finally { await pool.end(); }
}
