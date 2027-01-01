"""Offline V10 exact fixed read-only route extension; inert factory required."""
import bridge as b
from check import need

class InertV10ReadOnlyHTTP(b.ReadOnlyHTTP):
    def __init__(self,token,setup,run_id,connection_factory):
        need(connection_factory is not None,"inert-factory-required")
        super().__init__(token,setup,run_id,connection_factory=connection_factory)
    def get(self,key,value=None):
        if key=="main_ref":
            need(value is None,"fixed-main-no-input")
            return self._read("GET",b.PREFIX+"/git/ref/heads/main",None)
        return super().get(key,value)
