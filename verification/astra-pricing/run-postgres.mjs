// Verification-only adapter. PGlite runs in memory and opens no network connection.
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";

const require = createRequire(import.meta.url);
const { PGlite } = require(process.env.ASTRA_PGLITE_MODULE
  ? resolve(process.env.ASTRA_PGLITE_MODULE)
  : "@electric-sql/pglite");
const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const cases = Buffer.concat(chunks).toString("utf8");
const sql = await readFile(new URL("../../db/prototypes/astra_pricing.sql", import.meta.url), "utf8");
const pg = new PGlite();
try {
  const run = async () => (await pg.query(`
    SELECT CASE WHEN v = 'null'::jsonb THEN NULL ELSE
      pg_temp.astra_standard_cost((v->>0)::bigint, (v->>1)::bigint, (v->>2)::bigint,
        (v->>3)::numeric, (v->>4)::numeric, (v->>5)::numeric)::text END AS amount
    FROM jsonb_array_elements($1::jsonb) WITH ORDINALITY AS item(v, n)
    ORDER BY n
  `, [cases])).rows.map(row => row.amount);
  await pg.exec(sql);
  const exact = await run();
  const mutatedSQL = sql.replace("* 0.000001::numeric", "* 0.00001::numeric");
  if (mutatedSQL === sql) throw new Error("SQL scaling mutation did not apply");
  await pg.exec(mutatedSQL);
  console.log(JSON.stringify({exact, wrongScale: await run()}));
} finally {
  await pg.close();
}
