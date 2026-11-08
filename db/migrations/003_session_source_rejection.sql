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
  ELSIF inp IS NULL OR outp IS NULL OR e#>>'{usage,quality}' NOT IN ('reported','derived') THEN
   st:='insufficient_usage';
  ELSE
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
  INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,amount,
   currency,price_id,assumptions) VALUES(eid,1,gen_random_uuid(),met,st,amt,
   CASE WHEN p.price_id IS NOT NULL THEN p.currency END,p.price_id,
   jsonb_build_object('text_only',true,'reasoning_in_output',true));
  UPDATE devices SET last_event_at=now() WHERE id=bound_device;
  results:=results||jsonb_build_array(jsonb_build_object('event_id',eid,'status','accepted'));
 END LOOP;
 RETURN results;
END $$;
