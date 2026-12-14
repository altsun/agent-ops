import {admittedDashboardSql} from '../src/dashboard-admission.mjs';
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

it('sends a read-only Neon batch with the local timeout before the dashboard query', async () => {
  const {neonDashboardDatabase,dashboardQuery}=await import('../src/database.js');
  const fetch = vi.fn<typeof globalThis.fetch>().mockResolvedValue(new Response(JSON.stringify({
    results: [
      {fields:[],rows:[]},
      {fields:[{name:'report_rows',dataTypeID:3802}],rows:[['[{"label":"dashboard fixture"}]']]},
    ],
  })));
  vi.stubGlobal('fetch',fetch);
  const text='SELECT $1::text AS label';
  const db=neonDashboardDatabase('postgresql://fake:fake@database.invalid/test');
  await expect(dashboardQuery(db,text,['dashboard fixture'])).resolves.toEqual([{label:'dashboard fixture'}]);
  expect(fetch).toHaveBeenCalledTimes(1);
  const request=fetch.mock.calls[0]![1]!;
  expect(new Headers(request.headers).get('Neon-Batch-Read-Only')).toBe('true');
  expect(JSON.parse(String(request.body))).toEqual({queries:[
    {query:"SET LOCAL statement_timeout = '4000ms'",params:[]},
    {query:admittedDashboardSql(text),params:['dashboard fixture']},
  ]});
  const legacy=neonDatabase('postgresql://fake:fake@database.invalid/test');
  await expect(dashboardQuery(legacy,text,['must not bypass'])).rejects.toThrow('dashboard_transaction_required');
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('rolls back a TCP dashboard timeout and leaves ordinary queries outside that transaction', async () => {
  const {tcpDatabase,dashboardQuery}=await import('../src/database.js');
  const release=vi.fn();
  const cancelled=Object.assign(new Error('fixture timeout'),{code:'57014'});
  const clientQuery=vi.fn().mockResolvedValueOnce({}).mockResolvedValueOnce({}).mockRejectedValueOnce(cancelled).mockResolvedValueOnce({});
  const ordinaryQuery=vi.fn().mockResolvedValue({rows:[{label:'ordinary fixture'}]});
  const db=tcpDatabase({connect:async()=>({query:clientQuery,release}),query:ordinaryQuery} as never);
  await expect(dashboardQuery(db,'SELECT $1::text AS label',['slow fixture'])).rejects.toBe(cancelled);
  expect(clientQuery.mock.calls).toEqual([
    ['BEGIN READ ONLY'],["SET LOCAL statement_timeout = '4000ms'"],
    [admittedDashboardSql('SELECT $1::text AS label'),['slow fixture']],['ROLLBACK'],
  ]);
  expect(release).toHaveBeenCalledWith(false);
  await expect(db.query('SELECT $1::text AS label',['ordinary fixture'])).resolves.toEqual([{label:'ordinary fixture'}]);
  expect(ordinaryQuery).toHaveBeenCalledWith('SELECT $1::text AS label',['ordinary fixture']);
});
