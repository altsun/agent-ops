class Response:
    def __init__(self,status,body,headers=None):
        self.status=status;self.body=body;self.idx=0
        self.headers={"X-RateLimit-Remaining":"99","Content-Length":str(len(body))}
        if headers:self.headers.update(headers)
    def getheader(self,name):return self.headers.get(name)
    def read1(self,count):
        result=self.body[self.idx:self.idx+count];self.idx+=len(result);return result
