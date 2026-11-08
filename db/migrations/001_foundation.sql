CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE devices(id uuid PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
 last_event_at timestamptz);
CREATE TABLE projects(id uuid PRIMARY KEY, slug text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), archived_at timestamptz);
CREATE TABLE sessions(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 device_id uuid NOT NULL REFERENCES devices, agent_provider text NOT NULL,
 native_session_id text NOT NULL, source text NOT NULL, first_seen_at timestamptz NOT NULL,
 last_seen_at timestamptz NOT NULL,
 UNIQUE(device_id,agent_provider,native_session_id));
CREATE TABLE telemetry_events(
 event_id uuid PRIMARY KEY,
 envelope jsonb NOT NULL,
 device_id uuid NOT NULL REFERENCES devices,
 project_id uuid NOT NULL REFERENCES projects,
 session_id uuid REFERENCES sessions,
 event_kind text NOT NULL CHECK(event_kind IN ('model.request.finished','session.started',
  'turn.stopped','session.ended','session.interrupted')),
 occurred_at timestamptz NOT NULL,
 received_at timestamptz NOT NULL DEFAULT now(),
 input_tokens bigint CHECK(input_tokens BETWEEN 0 AND 9007199254740991),
 cached_input_tokens bigint CHECK(cached_input_tokens BETWEEN 0 AND 9007199254740991),
 output_tokens bigint CHECK(output_tokens BETWEEN 0 AND 9007199254740991),
 reasoning_output_tokens bigint CHECK(reasoning_output_tokens BETWEEN 0 AND 9007199254740991),
 CHECK(cached_input_tokens<=input_tokens), CHECK(reasoning_output_tokens<=output_tokens),
 CHECK(event_id=(envelope->>'event_id')::uuid),
 CHECK(device_id=(envelope->>'device_id')::uuid),
 CHECK(project_id=(envelope->>'project_id')::uuid),
 CHECK(event_kind=envelope->>'event_kind'),
 CHECK(envelope->>'billing_mode' IN ('api_metered','chatgpt_subscription','unknown')),
 CHECK(envelope->>'status' IN ('completed','failed','cancelled','unknown')),
 CHECK(envelope->>'source' IN ('codex_native_hook','normalized_import'))
);
CREATE INDEX telemetry_project_time_idx ON telemetry_events(project_id,occurred_at);
CREATE INDEX telemetry_device_time_idx ON telemetry_events(device_id,occurred_at);
CREATE INDEX telemetry_model_time_idx ON telemetry_events((envelope->>'model'),occurred_at);

CREATE TABLE price_versions(
 price_id uuid PRIMARY KEY, model_provider text NOT NULL, model_id text NOT NULL,
 service_tier text, modality text NOT NULL DEFAULT 'text' CHECK(modality='text'),
 currency text NOT NULL CHECK(currency='USD'),
 unit text NOT NULL DEFAULT 'per_million_tokens' CHECK(unit='per_million_tokens'),
 input_rate numeric(30,12) NOT NULL CHECK(input_rate>=0),
 cached_input_rate numeric(30,12) CHECK(cached_input_rate>=0),
 output_rate numeric(30,12) NOT NULL CHECK(output_rate>=0),
 effective_from timestamptz NOT NULL, effective_to timestamptz,
 source_url text NOT NULL, verified_at timestamptz NOT NULL,
 verification_status text NOT NULL CHECK(verification_status IN ('verified','example')),
 equivalent_verified boolean NOT NULL DEFAULT false,
 mapping_notes text,
 CHECK(effective_to IS NULL OR effective_to>effective_from),
 EXCLUDE USING gist(model_provider WITH =, model_id WITH =,
  (coalesce(service_tier,'')) WITH =, modality WITH =,
  tstzrange(effective_from,effective_to,'[)') WITH &&)
);
CREATE TABLE cost_evaluations(
 event_id uuid NOT NULL REFERENCES telemetry_events, revision integer NOT NULL CHECK(revision>0),
 calculation_run_id uuid NOT NULL, metric text CHECK(metric IN ('api_estimate','api_equivalent')),
 status text NOT NULL CHECK(status IN ('priced','unpriced','insufficient_usage',
  'unsupported','not_applicable')),
 amount numeric(38,12), currency text, price_id uuid REFERENCES price_versions,
 calculator_version text NOT NULL DEFAULT '0.1.0', assumptions jsonb NOT NULL DEFAULT '{}',
 evaluated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(event_id,revision),
 UNIQUE(event_id,calculation_run_id),
 CHECK((status='priced' AND amount IS NOT NULL AND currency IS NOT NULL)
  OR (status<>'priced' AND amount IS NULL))
);
CREATE VIEW current_cost_evaluations AS
 SELECT DISTINCT ON(event_id) * FROM cost_evaluations ORDER BY event_id,revision DESC;

CREATE FUNCTION immutable_usage() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'usage_is_append_only'; END $$;
CREATE TRIGGER telemetry_immutable BEFORE UPDATE OR DELETE ON telemetry_events
 FOR EACH ROW EXECUTE FUNCTION immutable_usage();

-- One round trip / one transaction under TCP and Neon HTTP. No asynchronous ACK.
CREATE FUNCTION ingest_events(items jsonb, bound_device uuid, can_register boolean,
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
    RETURNING id INTO sid;
   IF (SELECT source FROM sessions WHERE id=sid)<>e->>'source' THEN
    RAISE EXCEPTION 'session_source_conflict';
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
