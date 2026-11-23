-- Safety: do not reuse GPT-6.2 Standard short-context rates without
-- independently reviewed per-request processing-tier evidence. Capture hooks
-- do not reliably expose billing processing tier; missing evidence stays unpriced.
-- Only an admin can attest a request after reviewing provider billing metadata.
CREATE TABLE pricing_request_attestations(
 event_id uuid PRIMARY KEY REFERENCES telemetry_events(event_id),
 payload jsonb NOT NULL,
 processing_tier text NOT NULL CHECK(processing_tier='standard'),
 verified_input_tokens bigint NOT NULL CHECK(verified_input_tokens BETWEEN 0 AND 272000),
 verification_source text NOT NULL
   CHECK(verification_source='operator_reviewed_provider_request'),
 evidence_sha256 text NOT NULL CHECK(evidence_sha256 ~ '^[a-f0-9]{64}$'),
 attested_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION attest_pricing_context(request jsonb) RETURNS jsonb
 LANGUAGE plpgsql AS $$
DECLARE eid uuid:=(request->>'event_id')::uuid;
 prior jsonb; ev telemetry_events%ROWTYPE;
BEGIN
 IF request->>'processing_tier'<>'standard'
   OR request->>'verification_source'<>'operator_reviewed_provider_request'
   OR (request->>'verified_input_tokens')::bigint NOT BETWEEN 0 AND 272000
   OR request->>'evidence_sha256' !~ '^[a-f0-9]{64}$'
 THEN RAISE EXCEPTION 'invalid_pricing_attestation'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(eid::text,0));
 SELECT payload INTO prior FROM pricing_request_attestations WHERE event_id=eid;
 IF FOUND THEN
  IF prior<>request THEN RAISE EXCEPTION 'pricing_attestation_conflict'; END IF;
  RETURN jsonb_build_object('event_id',eid,'duplicate',true);
 END IF;
 SELECT * INTO ev FROM telemetry_events WHERE event_id=eid;
 IF NOT FOUND OR ev.event_kind<>'model.request.finished'
   OR ev.envelope->>'model' NOT IN ('gpt-6.2-sol','gpt-6.2-astra')
   OR ev.envelope->>'billing_mode'<>'api_metered'
   OR ev.input_tokens IS DISTINCT FROM (request->>'verified_input_tokens')::bigint
   OR ev.output_tokens IS NULL
 THEN RAISE EXCEPTION 'pricing_attestation_ineligible'; END IF;
 INSERT INTO pricing_request_attestations(event_id,payload,processing_tier,
   verified_input_tokens,verification_source,evidence_sha256)
 VALUES(eid,request,request->>'processing_tier',
   (request->>'verified_input_tokens')::bigint,request->>'verification_source',
   request->>'evidence_sha256');
 RETURN jsonb_build_object('event_id',eid,'duplicate',false);
END $$;

-- Recreate both current routines without editing historical migrations. The
-- only changes from 004 are the GPT-6.2 short-context/tier evidence gates.
-- Preserve cache writes in envelopes; missing writes remain unknown.
-- shortcut: write rates/lifetimes are not in the price contract; keep these costs unknown until supported.
-- Reject permanent session conflicts per event without rolling back valid batch peers.
CREATE OR REPLACE FUNCTION ingest_events(items jsonb, bound_device uuid, can_register boolean,
 allow_examples boolean DEFAULT false) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE e jsonb; old jsonb; eid uuid; sid uuid; p price_versions%ROWTYPE;
 met text; st text; amt numeric(38,12); inp bigint; cached bigint; outp bigint;
 results jsonb := '[]';
BEGIN
 INSERT INTO devices(id) VALUES(bound_device) ON CONFLICT DO NOTHING;
 -- Stable lock order prevents overlapping batches from deadlocking on event IDs.
 FOR e IN SELECT value FROM jsonb_array_elements(items) ORDER BY value->>'event_id' LOOP
  eid := (e->>'event_id')::uuid;
  PERFORM pg_advisory_xact_lock(hashtextextended(eid::text,0));
  IF (e->>'device_id')::uuid<>bound_device THEN
   RAISE EXCEPTION 'device_mismatch';
  END IF;
  SELECT envelope INTO old FROM telemetry_events WHERE event_id=eid;
  IF FOUND THEN
   IF old=e THEN
    results:=results||jsonb_build_array(jsonb_build_object('event_id',eid,'status','duplicate'));
   ELSE
    results:=results||jsonb_build_array(jsonb_build_object('event_id',eid,'status','rejected',
     'code','event_id_conflict','retryable',false));
   END IF;
   CONTINUE;
  END IF;
  IF NOT EXISTS(SELECT FROM projects WHERE id=(e->>'project_id')::uuid) THEN
   IF NOT can_register THEN
    results:=results||jsonb_build_array(jsonb_build_object('event_id',eid,'status','rejected',
     'code','project_unregistered','retryable',false));
    CONTINUE;
   END IF;
   INSERT INTO projects(id,slug) VALUES((e->>'project_id')::uuid,e->>'project_slug')
    ON CONFLICT DO NOTHING;
  END IF;
  sid:=NULL;
  IF e->>'native_session_id' IS NOT NULL THEN
   INSERT INTO sessions(device_id,agent_provider,native_session_id,source,first_seen_at,last_seen_at)
    VALUES(bound_device,e->>'agent_provider',e->>'native_session_id',e->>'source',
     (e->>'occurred_at')::timestamptz,(e->>'occurred_at')::timestamptz)
    ON CONFLICT(device_id,agent_provider,native_session_id) DO UPDATE
    SET last_seen_at=greatest(sessions.last_seen_at,excluded.last_seen_at)
    WHERE sessions.source=excluded.source
    RETURNING id INTO sid;
   IF NOT FOUND THEN
    results:=results||jsonb_build_array(jsonb_build_object('event_id',eid,'status','rejected',
     'code','session_source_conflict','retryable',false));
    CONTINUE;
   END IF;
  END IF;
  inp:=(e#>>'{usage,input_tokens}')::bigint;
  cached:=(e#>>'{usage,cached_input_tokens}')::bigint;
  outp:=(e#>>'{usage,output_tokens}')::bigint;
  INSERT INTO telemetry_events(event_id,envelope,device_id,project_id,session_id,event_kind,
   occurred_at,input_tokens,cached_input_tokens,output_tokens,reasoning_output_tokens)
   VALUES(eid,e,bound_device,(e->>'project_id')::uuid,sid,e->>'event_kind',
    (e->>'occurred_at')::timestamptz,inp,cached,outp,
    (e#>>'{usage,reasoning_output_tokens}')::bigint);
  met:=CASE e->>'billing_mode' WHEN 'api_metered' THEN 'api_estimate'
   WHEN 'chatgpt_subscription' THEN 'api_equivalent' END;
  amt:=NULL; p:=NULL; st:='unpriced';
  IF e->>'event_kind'<>'model.request.finished' OR met IS NULL THEN
   st:='not_applicable';
  ELSIF inp IS NULL OR outp IS NULL
    OR (e#>>'{usage,cache_write_input_tokens}')::bigint IS DISTINCT FROM 0::bigint
    OR e#>>'{usage,quality}' NOT IN ('reported','derived') THEN
   st:='insufficient_usage';
  ELSE
   -- GPT-6.2 catalog rates are Standard short-context only. They are not a
   -- default when processing tier is unknown, even if total input is small.
   -- Evidence is admin-attested against an observed provider request.
   IF e->>'model' NOT IN ('gpt-6.2-sol','gpt-6.2-astra') OR
      (inp <= 272000 AND EXISTS (
        SELECT 1 FROM pricing_request_attestations att
        WHERE att.event_id=eid AND att.processing_tier='standard'
          AND att.verified_input_tokens=inp
      )) THEN
   SELECT * INTO p FROM price_versions WHERE model_provider=e->>'model_provider'
    AND model_id=e->>'model' AND service_tier IS NULL
    AND effective_from<=(e->>'occurred_at')::timestamptz
    AND (effective_to IS NULL OR effective_to>(e->>'occurred_at')::timestamptz)
    AND (verification_status='verified' OR allow_examples)
    AND (met<>'api_equivalent' OR equivalent_verified);
   IF FOUND THEN
    IF (cached IS NULL AND p.cached_input_rate IS DISTINCT FROM p.input_rate)
     OR (cached>0 AND p.cached_input_rate IS NULL) THEN
     st:='insufficient_usage';
    ELSE
     amt:=((inp-coalesce(cached,0))*p.input_rate
      +coalesce(cached,0)*coalesce(p.cached_input_rate,p.input_rate)
      +outp*p.output_rate)/1000000::numeric;
     st:='priced';
    END IF;
   END IF;
   END IF;
  END IF;
  INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,amount,
   currency,price_id,assumptions) VALUES(eid,1,gen_random_uuid(),met,st,amt,
   CASE WHEN p.price_id IS NOT NULL THEN p.currency END,p.price_id,
   jsonb_build_object('text_only',true,'reasoning_in_output',true));
  UPDATE devices SET last_event_at=now() WHERE id=bound_device;
  results:=results||jsonb_build_array(jsonb_build_object('event_id',eid,'status','accepted'));
 END LOOP;
 RETURN results;
END $$;

CREATE OR REPLACE FUNCTION reprice_events(request jsonb, allow_examples boolean DEFAULT false)
 RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE prior reprice_operations%ROWTYPE; event telemetry_events%ROWTYPE;
 p price_versions%ROWTYPE; met text; st text; amt numeric(38,12); rev integer; n integer:=0;
 lower_bound timestamptz:=(request->>'from')::timestamptz;
 upper_bound timestamptz:=(request->>'to')::timestamptz;
BEGIN
 IF upper_bound<=lower_bound OR upper_bound-lower_bound>interval '366 days'
 THEN RAISE EXCEPTION 'invalid_range'; END IF;
 -- Serialize administrative repricing; ingest locks are acquired in event-id order.
 PERFORM pg_advisory_xact_lock(91827643);
 SELECT * INTO prior FROM reprice_operations WHERE operation_id=(request->>'operation_id')::uuid;
 IF FOUND THEN
  IF prior.payload<>request THEN RAISE EXCEPTION 'operation_id_conflict'; END IF;
  RETURN jsonb_build_object('affected',prior.affected,'duplicate',true);
 END IF;
 IF (SELECT count(*) FROM telemetry_events WHERE occurred_at>=lower_bound
  AND occurred_at<upper_bound AND (request->>'project_id' IS NULL
   OR project_id=(request->>'project_id')::uuid))>10000
 THEN RAISE EXCEPTION 'reprice_scope_too_large'; END IF;
 FOR event IN SELECT * FROM telemetry_events WHERE occurred_at>=lower_bound
  AND occurred_at<upper_bound AND (request->>'project_id' IS NULL
   OR project_id=(request->>'project_id')::uuid) ORDER BY event_id LOOP
  PERFORM pg_advisory_xact_lock(hashtextextended(event.event_id::text,0));
  met:=CASE event.envelope->>'billing_mode' WHEN 'api_metered' THEN 'api_estimate'
   WHEN 'chatgpt_subscription' THEN 'api_equivalent' END;
  amt:=NULL; p:=NULL; st:='unpriced';
  IF event.event_kind<>'model.request.finished' OR met IS NULL THEN st:='not_applicable';
  ELSIF event.input_tokens IS NULL OR event.output_tokens IS NULL
    OR (event.envelope#>>'{usage,cache_write_input_tokens}')::bigint IS DISTINCT FROM 0::bigint
    OR event.envelope#>>'{usage,quality}' NOT IN ('reported','derived')
  THEN st:='insufficient_usage';
  ELSE
   IF event.envelope->>'model' NOT IN ('gpt-6.2-sol','gpt-6.2-astra') OR
      (event.input_tokens <= 272000 AND EXISTS (
        SELECT 1 FROM pricing_request_attestations att
        WHERE att.event_id=event.event_id AND att.processing_tier='standard'
          AND att.verified_input_tokens=event.input_tokens
      )) THEN
   SELECT * INTO p FROM price_versions WHERE model_provider=event.envelope->>'model_provider'
    AND model_id=event.envelope->>'model' AND service_tier IS NULL
    AND effective_from<=event.occurred_at AND (effective_to IS NULL OR effective_to>event.occurred_at)
    AND (verification_status='verified' OR allow_examples)
    AND (met<>'api_equivalent' OR equivalent_verified);
   IF FOUND THEN
    IF (event.cached_input_tokens IS NULL AND p.cached_input_rate IS DISTINCT FROM p.input_rate)
      OR (event.cached_input_tokens>0 AND p.cached_input_rate IS NULL)
    THEN st:='insufficient_usage';
    ELSE
     amt:=((event.input_tokens-coalesce(event.cached_input_tokens,0))*p.input_rate
       +coalesce(event.cached_input_tokens,0)*coalesce(p.cached_input_rate,p.input_rate)
       +event.output_tokens*p.output_rate)/1000000::numeric;
     st:='priced';
    END IF;
   END IF;
   END IF;
  END IF;
  SELECT max(revision)+1 INTO rev FROM cost_evaluations WHERE event_id=event.event_id;
  INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,amount,
   currency,price_id,assumptions) VALUES(event.event_id,rev,(request->>'operation_id')::uuid,
   met,st,amt,CASE WHEN p.price_id IS NOT NULL THEN p.currency END,p.price_id,
   jsonb_build_object('text_only',true,'reasoning_in_output',true,'explicit_reprice',true));
  n:=n+1;
 END LOOP;
 INSERT INTO reprice_operations VALUES((request->>'operation_id')::uuid,request,n,now());
 RETURN jsonb_build_object('affected',n,'duplicate',false);
END $$;
