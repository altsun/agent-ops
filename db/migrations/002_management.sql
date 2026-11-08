-- Administrative imports are explicit, bounded, transactional and retry safe.
CREATE TABLE admin_imports(
 kind text NOT NULL, identity text NOT NULL, payload jsonb NOT NULL,
 imported_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(kind,identity));
CREATE TABLE expenses(
 external_id text NOT NULL, source text NOT NULL, account_alias text NOT NULL,
 category text NOT NULL CHECK(category IN ('subscription','api','infrastructure','refund','credit')),
 currency text NOT NULL CHECK(currency ~ '^[A-Z]{3}$'),
 amount numeric(38,12) NOT NULL, paid_at timestamptz NOT NULL,
 period_start date NOT NULL, period_end date NOT NULL, related_external_id text,
 PRIMARY KEY(external_id,source,account_alias), CHECK(period_end>period_start),
 CHECK(amount>=0 OR (category IN ('refund','credit') AND related_external_id IS NOT NULL)));
CREATE INDEX expenses_time_idx ON expenses(paid_at);
CREATE TABLE budgets(
 id text NOT NULL, version integer NOT NULL CHECK(version>0), payload jsonb NOT NULL,
 PRIMARY KEY(id,version));
CREATE TABLE budget_notifications(
 budget_id text NOT NULL, version integer NOT NULL, period_start timestamptz NOT NULL,
 threshold integer NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(budget_id,version,period_start,threshold),
 FOREIGN KEY(budget_id,version) REFERENCES budgets(id,version));
CREATE TABLE reprice_operations(
 operation_id uuid PRIMARY KEY, payload jsonb NOT NULL, affected integer NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now());

CREATE FUNCTION import_admin(kind text, items jsonb, allow_examples boolean DEFAULT false)
 RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE item jsonb; v_identity text; prior jsonb; imported integer:=0;
BEGIN
 IF kind NOT IN ('pricing','expenses','budgets') OR jsonb_array_length(items) NOT BETWEEN 1 AND 100
 THEN RAISE EXCEPTION 'invalid_import'; END IF;
 -- All imports take the same advisory lock for consistent concurrent retries.
 PERFORM pg_advisory_xact_lock(91827642);
 FOR item IN SELECT value FROM jsonb_array_elements(items) LOOP
  v_identity:=CASE kind WHEN 'pricing' THEN item->>'price_id'
    WHEN 'expenses' THEN jsonb_build_array(item->>'external_id',item->>'source',
      item->>'account_alias')::text
    ELSE jsonb_build_array(item->>'id',item->>'version')::text END;
  SELECT a.payload INTO prior FROM admin_imports a
   WHERE a.kind=import_admin.kind AND a.identity=v_identity;
  IF FOUND THEN
   IF prior<>item THEN RAISE EXCEPTION 'import_id_conflict'; END IF;
   CONTINUE;
  END IF;
  IF kind='pricing' THEN
   IF item->>'verification_status'='example' AND NOT allow_examples
   THEN RAISE EXCEPTION 'example_price_forbidden'; END IF;
   INSERT INTO price_versions(price_id,model_provider,model_id,currency,input_rate,
    cached_input_rate,output_rate,effective_from,effective_to,source_url,verified_at,
    verification_status,equivalent_verified)
   VALUES((item->>'price_id')::uuid,item->>'model_provider',item->>'model_id',item->>'currency',
    (item->>'input_rate')::numeric,(item->>'cached_input_rate')::numeric,
    (item->>'output_rate')::numeric,(item->>'effective_from')::timestamptz,
    (item->>'effective_to')::timestamptz,item->>'source_url',(item->>'verified_at')::timestamptz,
    item->>'verification_status',(item->>'equivalent_verified')::boolean);
  ELSIF kind='expenses' THEN
   IF item->>'category' IN ('refund','credit') AND NOT EXISTS(
    SELECT FROM expenses e WHERE e.external_id=item->>'related_external_id'
      AND e.account_alias=item->>'account_alias' AND e.source=item->>'source'
      AND e.currency=item->>'currency' AND e.amount>0)
   THEN RAISE EXCEPTION 'refund_reference_required'; END IF;
   INSERT INTO expenses VALUES(item->>'external_id',item->>'source',item->>'account_alias',
    item->>'category',item->>'currency',(item->>'amount')::numeric,
    (item->>'paid_at')::timestamptz,(item->>'period_start')::date,(item->>'period_end')::date,
    item->>'related_external_id');
  ELSE
   IF (item->>'amount')::numeric<=0 THEN RAISE EXCEPTION 'positive_budget_required'; END IF;
   IF NOT EXISTS(SELECT FROM pg_timezone_names WHERE name=item->>'timezone')
   THEN RAISE EXCEPTION 'invalid_timezone'; END IF;
   IF item->>'metric'='actual_expense' AND item#>>'{scope,type}'<>'global'
   THEN RAISE EXCEPTION 'expense_project_allocation_unsupported'; END IF;
   IF item->>'metric'<>'actual_expense' AND item->>'currency'<>'USD'
   THEN RAISE EXCEPTION 'estimate_currency_must_be_usd'; END IF;
   IF EXISTS(SELECT FROM budgets b WHERE b.id=item->>'id'
      AND b.version>=(item->>'version')::integer)
   THEN RAISE EXCEPTION 'budget_version_must_increase'; END IF;
   INSERT INTO budgets VALUES(item->>'id',(item->>'version')::integer,item);
  END IF;
  INSERT INTO admin_imports VALUES(kind,v_identity,item,now());
  imported:=imported+1;
 END LOOP;
 RETURN jsonb_build_object('imported',imported,'duplicates',jsonb_array_length(items)-imported);
END $$;

CREATE FUNCTION reprice_events(request jsonb, allow_examples boolean DEFAULT false)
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
    OR event.envelope#>>'{usage,quality}' NOT IN ('reported','derived')
  THEN st:='insufficient_usage';
  ELSE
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

CREATE FUNCTION budget_status(at_time timestamptz DEFAULT now()) RETURNS jsonb
 LANGUAGE plpgsql AS $$
DECLARE budget budgets%ROWTYPE; b jsonb; lower_bound timestamptz; upper_bound timestamptz;
 total numeric(38,12); missing bigint; threshold integer; state text; result jsonb:='[]';
BEGIN
 FOR budget IN SELECT DISTINCT ON(id) * FROM budgets ORDER BY id,version DESC LOOP
  b:=budget.payload;
  lower_bound:=date_trunc('month',at_time AT TIME ZONE (b->>'timezone'))
    AT TIME ZONE (b->>'timezone');
  upper_bound:=(date_trunc('month',at_time AT TIME ZONE (b->>'timezone'))+interval '1 month')
    AT TIME ZONE (b->>'timezone');
  IF b->>'metric'='actual_expense' THEN
   SELECT sum(amount) INTO total FROM expenses WHERE paid_at>=lower_bound AND paid_at<upper_bound
     AND currency=b->>'currency';
   missing:=0;
  ELSE
   SELECT sum(c.amount) FILTER(WHERE c.currency=b->>'currency'),
    count(*) FILTER(WHERE c.status<>'priced') INTO total,missing
   FROM telemetry_events e JOIN current_cost_evaluations c USING(event_id)
   WHERE e.occurred_at>=lower_bound AND e.occurred_at<upper_bound
    AND e.event_kind='model.request.finished' AND (c.metric=b->>'metric' OR c.metric IS NULL)
    AND (b#>>'{scope,type}'='global' OR e.project_id=(b#>>'{scope,project_id}')::uuid);
  END IF;
  state:=CASE WHEN total>=(b->>'amount')::numeric THEN 'exceeded'
   WHEN missing>0 OR total IS NULL THEN 'incomplete' ELSE 'within_received_data' END;
  FOR threshold IN SELECT value::integer FROM jsonb_array_elements_text(b->'notify_at_percent') LOOP
   IF total*100>=(b->>'amount')::numeric*threshold THEN
    INSERT INTO budget_notifications VALUES(budget.id,budget.version,lower_bound,threshold,now())
      ON CONFLICT DO NOTHING;
   END IF;
  END LOOP;
  result:=result||jsonb_build_array(jsonb_build_object('id',budget.id,'version',budget.version,
    'metric',b->>'metric','currency',b->>'currency','from',lower_bound,'to',upper_bound,
    'known_amount',total::text,'amount',b->>'amount','missing_events',missing::text,'status',state,
    'notifications',(SELECT coalesce(jsonb_agg(n.threshold ORDER BY n.threshold),'[]')
      FROM budget_notifications n WHERE n.budget_id=budget.id AND n.version=budget.version
      AND n.period_start=lower_bound)));
 END LOOP;
 RETURN result;
END $$;
