"""Exact already observed synthetic setup; public identities only."""
SCOPE={
    "repository":"altsun/agent-ops",
    "repository_id":1450053763,
    "owner_id":23631165,
    "target_ref":"refs/heads/mana-release-ledger-cas-pilot-20261231-01",
    "environment":"release-ledger-cas-pilot-20261231-01",
    "environment_id":32837533338,
    "rule_id":31013176,
    "genesis":"17acf2747bb0652b2b18133331c10fb1f1865a88",
    "genesis_tree":"41749d540ac3c8de6baa1f31ebf75105fd83bc13",
    "genesis_blob":"8ae16f33a61c3ba8d9f97cc82ca1056f3a4645f9",
    "rules_sha256":"c4cbfddb6177295acc86ef43d656b4189cd7521c6a9cd43049c2a6570ead358d",
    "ruleset_public_sha256":"dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58",
    "environment_sha256":"12fceaec2df6b511a478ac0e3f5431cce89a6a0f4713b83ec5237fec3f782dbe",
    "ruleset_updated_at":"2027-01-01T09:51:55.357+07:00",
    "environment_updated_at":"2027-01-01T02:47:56Z",
}
def scope_setup(s):
    if type(s) is not dict or not all(type(s.get(k)) is type(want) and s[k]==want for k,want in SCOPE.items()):
        raise ValueError("exact-synthetic-scope")
