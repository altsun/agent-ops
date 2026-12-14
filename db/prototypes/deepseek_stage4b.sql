-- Stage 4B: disposable PostgreSQL experiment ONLY. Included with --stage4b.
-- Never load as a production migration. All decisions/evidence remain synthetic.
DO $$ BEGIN
 IF current_user <> 'preview' OR current_database() <> 'postgres'
    OR inet_server_addr() IS NOT NULL OR current_setting('listen_addresses') <> ''
    OR to_regprocedure('deepseek_offline.commit_decision(jsonb,uuid,uuid,text,uuid,text)') IS NULL
    OR EXISTS(SELECT 1 FROM public.telemetry_events)
    OR EXISTS(SELECT 1 FROM public.deepseek_catalog_imports)
    OR EXISTS(SELECT 1 FROM deepseek_offline.decisions)
 THEN RAISE EXCEPTION 'deepseek_stage4b_fresh_offline_cluster_required'; END IF;
END $$;

-- A single durable job per correction/revocation, regardless of scope size.
-- Only the cursor and counters are mutable. The authorizing decision is immutable.
CREATE TABLE deepseek_offline.reprice_jobs (
 action_id uuid PRIMARY KEY REFERENCES deepseek_offline.decisions(action_id),
 through_event_id uuid,
 after_event_id uuid,
 scanned bigint NOT NULL DEFAULT 0 CHECK(scanned>=0),
 revised bigint NOT NULL DEFAULT 0 CHECK(revised>=0 AND revised<=scanned),
 completed_at timestamptz,
 CHECK((after_event_id IS NULL)=(scanned=0)),
 CHECK(after_event_id IS NULL OR (through_event_id IS NOT NULL AND after_event_id<=through_event_id))
);
CREATE TABLE deepseek_offline.reprice_batches (
 request_id uuid PRIMARY KEY,
 action_id uuid NOT NULL REFERENCES deepseek_offline.reprice_jobs(action_id),
 batch_size integer NOT NULL CHECK(batch_size BETWEEN 1 AND 1000),
 result jsonb NOT NULL,
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER jobs_no_delete BEFORE DELETE ON deepseek_offline.reprice_jobs
 FOR EACH ROW EXECUTE FUNCTION public.immutable_usage();
CREATE TRIGGER jobs_no_truncate BEFORE TRUNCATE ON deepseek_offline.reprice_jobs
 FOR EACH STATEMENT EXECUTE FUNCTION public.ds_storage_guard_truncate();
CREATE TRIGGER batches_immutable BEFORE UPDATE OR DELETE ON deepseek_offline.reprice_batches
 FOR EACH ROW EXECUTE FUNCTION public.immutable_usage();
CREATE TRIGGER batches_no_truncate BEFORE TRUNCATE ON deepseek_offline.reprice_batches
 FOR EACH STATEMENT EXECUTE FUNCTION public.ds_storage_guard_truncate();

-- A missing or stale decision ID fails closed, including malformed provenance.
-- STABLE makes both lookups use the calling statement's MVCC snapshot.
CREATE FUNCTION deepseek_offline.price_is_current(p_event_id uuid,p_assumptions jsonb)
 RETURNS boolean LANGUAGE sql STABLE
 SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
 SELECT coalesce((SELECT d.action<>'revoke' AND
     d.action_id::text=p_assumptions#>>'{deepseek,event_action_id}'
   FROM deepseek_offline.decisions d WHERE d.event_id=p_event_id
   ORDER BY d.sequence_id DESC LIMIT 1),false)
 AND coalesce((SELECT d.action<>'revoke' AND
     d.action_id::text=p_assumptions#>>'{deepseek,rate_action_id}'
   FROM deepseek_offline.decisions d
   WHERE d.version_id=p_assumptions#>>'{deepseek,version_id}'
   ORDER BY d.sequence_id DESC LIMIT 1),false);
$$;

-- The ledger is untouched. Only the report/budget-facing projection changes.
-- Never filter to older priced revisions when the newest revision is invalid.
CREATE OR REPLACE VIEW public.current_cost_evaluations AS
 SELECT c.event_id,c.revision,c.calculation_run_id,c.metric,
  CASE WHEN gate.visible THEN c.status ELSE 'unpriced' END AS status,
  (CASE WHEN gate.visible THEN c.amount ELSE NULL END)::numeric(38,12) AS amount,
  CASE WHEN gate.visible THEN c.currency ELSE NULL END AS currency,
  CASE WHEN gate.visible THEN c.price_id ELSE NULL END AS price_id,
  c.calculator_version,
  CASE WHEN gate.visible THEN c.assumptions ELSE
   (CASE WHEN jsonb_typeof(c.assumptions)='object' THEN c.assumptions ELSE '{}'::jsonb END)||
   jsonb_build_object('stage4_pending_reprice',true,'deepseek',
    (CASE WHEN jsonb_typeof(c.assumptions->'deepseek')='object'
     THEN c.assumptions->'deepseek' ELSE '{}'::jsonb END)||
    jsonb_build_object('status','unpriced','amount',NULL,'currency',NULL,
      'reason','decision_changed_pending_reprice'))
   END AS assumptions,
  c.evaluated_at
 FROM (SELECT DISTINCT ON(event_id) * FROM public.cost_evaluations ORDER BY event_id,revision DESC) c
 JOIN public.telemetry_events e USING(event_id)
 CROSS JOIN LATERAL (SELECT CASE WHEN c.status='priced' AND e.envelope->>'model_provider'='deepseek'
   THEN deepseek_offline.price_is_current(c.event_id,c.assumptions) ELSE true END AS visible
   OFFSET 0) gate;

-- Retain the exact Stage 3 validation, predecessor rules, gate lock and replay
-- semantics. In this variant affected=0 means no synchronous revision writes.
CREATE OR REPLACE FUNCTION deepseek_offline.commit_decision(request jsonb,aid uuid,prior_id uuid,
 vid text,eid uuid,act text) RETURNS jsonb LANGUAGE plpgsql
 SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
DECLARE horizon uuid;
BEGIN
 INSERT INTO deepseek_offline.decisions(action_id,previous_action_id,version_id,event_id,action,payload,affected)
 VALUES(aid,prior_id,vid,eid,act,request,0);
 IF act<>'activate' THEN
  -- Freeze the upper keyset bound with a single index seek; later arrivals
  -- cannot carry a stale priced revision because they use the same gate.
  IF eid IS NOT NULL THEN horizon:=eid;
  ELSE
   SELECT event_id INTO horizon FROM public.telemetry_events
    WHERE envelope->>'model_provider'='deepseek' ORDER BY event_id DESC LIMIT 1;
  END IF;
  INSERT INTO deepseek_offline.reprice_jobs(action_id,through_event_id) VALUES(aid,horizon);
 END IF;
 RETURN jsonb_build_object('affected',0,'duplicate',false);
END $$;

-- Ordered UUID keyset over DeepSeek events: bound each transaction's candidate
-- rows, even if most of them do not belong to the revoked rate version.
CREATE INDEX offline_stage4b_deepseek_events ON public.telemetry_events(event_id)
 WHERE envelope->>'model_provider'='deepseek';

-- No external scheduler or dispatch. The caller chooses a job and a new UUID
-- per tick; the exact same request is replayable after a lost acknowledgement.
CREATE FUNCTION deepseek_offline.advance_job(p_action_id uuid,p_request_id uuid,p_batch_size integer DEFAULT 500)
 RETURNS jsonb LANGUAGE plpgsql
 SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
DECLARE job deepseek_offline.reprice_jobs%ROWTYPE;
 decision deepseek_offline.decisions%ROWTYPE;
 prior deepseek_offline.reprice_batches%ROWTYPE;
 c public.cost_evaluations%ROWTYPE;
 eid uuid; cursor_id uuid; scanned_now integer:=0; revised_now integer:=0;
 run_id uuid:=gen_random_uuid(); answer jsonb;
BEGIN
 IF p_action_id IS NULL OR p_request_id IS NULL OR p_batch_size IS NULL
  OR p_batch_size NOT BETWEEN 1 AND 1000 THEN RAISE EXCEPTION 'invalid_offline_batch'; END IF;
 -- Same lock and isolation as ingest/reprice/decision. Multiple workers are
 -- supported but serialize bounded transactions, not unbounded job scans.
 PERFORM deepseek_offline.lock_gate();
 SELECT * INTO prior FROM deepseek_offline.reprice_batches WHERE request_id=p_request_id;
 IF FOUND THEN
  IF prior.action_id IS DISTINCT FROM p_action_id OR prior.batch_size IS DISTINCT FROM p_batch_size
  THEN RAISE EXCEPTION 'offline_batch_id_conflict'; END IF;
  RETURN prior.result||jsonb_build_object('duplicate',true);
 END IF;
 SELECT * INTO job FROM deepseek_offline.reprice_jobs WHERE action_id=p_action_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'offline_job_missing'; END IF;
 SELECT * INTO STRICT decision FROM deepseek_offline.decisions WHERE action_id=p_action_id;
 cursor_id:=job.after_event_id;
 IF job.completed_at IS NULL THEN
  FOR eid IN SELECT e.event_id FROM public.telemetry_events e
    WHERE e.envelope->>'model_provider'='deepseek'
     AND e.event_id>=coalesce(decision.event_id,job.after_event_id,
       '00000000-0000-0000-0000-000000000000'::uuid)
     AND e.event_id<=job.through_event_id
     AND (job.after_event_id IS NULL OR e.event_id>job.after_event_id)
    ORDER BY e.event_id LIMIT p_batch_size LOOP
   cursor_id:=eid;
   scanned_now:=scanned_now+1;
   PERFORM pg_advisory_xact_lock(hashtextextended(eid::text,0));
   SELECT * INTO c FROM public.cost_evaluations WHERE event_id=eid ORDER BY revision DESC LIMIT 1;
   IF NOT FOUND OR c.status<>'priced' THEN CONTINUE; END IF;
   IF decision.version_id IS NOT NULL AND
    c.assumptions#>>'{deepseek,version_id}' IS DISTINCT FROM decision.version_id
   THEN CONTINUE; END IF;
   IF deepseek_offline.price_is_current(eid,c.assumptions) THEN CONTINUE; END IF;
   -- The existing trigger evaluates against the LATEST committed decisions,
   -- not against the older queued decision. It cannot resurrect revoked prices.
   INSERT INTO public.cost_evaluations(event_id,revision,calculation_run_id,metric,status,
    amount,currency,price_id,assumptions)
   VALUES(eid,c.revision+1,run_id,c.metric,'unpriced',NULL,NULL,NULL,
    jsonb_build_object('text_only',true,'reasoning_in_output',true,
     'stage4_job_action_id',p_action_id,'stage4_batch_id',p_request_id));
   revised_now:=revised_now+1;
  END LOOP;
  UPDATE deepseek_offline.reprice_jobs SET after_event_id=cursor_id,
   scanned=scanned+scanned_now,revised=revised+revised_now,
   completed_at=CASE WHEN scanned_now<p_batch_size THEN clock_timestamp() ELSE NULL END
   WHERE action_id=p_action_id RETURNING * INTO job;
 END IF;
 answer:=jsonb_build_object('action_id',p_action_id,'request_id',p_request_id,
  'run_id',run_id,'scanned',scanned_now,'revised',revised_now,'after_event_id',job.after_event_id,
  'total_scanned',job.scanned,'total_revised',job.revised,'done',job.completed_at IS NOT NULL,
  'duplicate',false);
 INSERT INTO deepseek_offline.reprice_batches(request_id,action_id,batch_size,result)
 VALUES(p_request_id,p_action_id,p_batch_size,answer);
 RETURN answer;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA deepseek_offline FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA deepseek_offline FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA deepseek_offline FROM PUBLIC;
