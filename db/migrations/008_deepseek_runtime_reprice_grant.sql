-- The existing reprice endpoint writes its idempotency record to
-- reprice_operations. The restricted production runtime role was provisioned
-- before that endpoint existed and has only SELECT on the table. Explicit
-- repricing of DeepSeek usage through the API needs INSERT there.
DO $$
BEGIN
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='agentops_api') THEN
  GRANT INSERT ON reprice_operations TO agentops_api;
 END IF;
END $$;
