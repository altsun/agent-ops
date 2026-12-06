import {afterEach, expect, it, vi} from 'vitest';
import {neonDatabase} from '../src/database.js';

afterEach(() => vi.unstubAllGlobals());

it('forwards SQL and separate parameters through the Neon HTTP driver', async () => {
  const fetch = vi.fn<typeof globalThis.fetch>().mockResolvedValue(new Response(JSON.stringify({
    fields: [{name: 'label', dataTypeID: 25}],
    rows: [['synthetic result']],
  })));
  vi.stubGlobal('fetch', fetch);

  const text = 'SELECT $1::text AS label WHERE $2::text IS NULL';
  const params = ["Synthetic O'Brien", null];
  const db = neonDatabase('postgresql://fake:fake@database.invalid/test');

  await expect(db.query(text, params)).resolves.toEqual([{label: 'synthetic result'}]);
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(JSON.parse(String(fetch.mock.calls[0]?.[1]?.body))).toEqual({
    query: text,
    params,
  });
});
