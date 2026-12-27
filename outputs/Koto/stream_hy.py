"""Optional per-user HY-MT runner. Authenticated loopback only, no request logging."""
import ctypes as ct
from ctypes import wintypes as wt
import http.client,json,os,secrets,socket,subprocess,time
from pathlib import Path

ROOT=Path(os.environ.get('LOCALAPPDATA',''))/'KotoQQMirror'/'hy-mt'
EXE=ROOT/'runtime'/'llama-server.exe'
MODEL=ROOT/'HY-MT1.5-1.8B-Q4_K_M.gguf'

def installed():
    return EXE.is_file() and MODEL.is_file() and MODEL.stat().st_size==1133080512

def lifetime(process):
    # KILL_ON_JOB_CLOSE prevents a detached model from surviving a Koto restart.
    k=ct.WinDLL('kernel32',use_last_error=True)
    k.CreateJobObjectW.restype=wt.HANDLE
    k.SetInformationJobObject.argtypes=[wt.HANDLE,ct.c_int,ct.c_void_p,wt.DWORD]
    k.AssignProcessToJobObject.argtypes=[wt.HANDLE,wt.HANDLE]
    k.CloseHandle.argtypes=[wt.HANDLE]
    job=k.CreateJobObjectW(None,None)
    if not job:raise ct.WinError(ct.get_last_error())
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION for 64-bit Windows.
    info=ct.create_string_buffer(144)
    wt.DWORD.from_buffer(info,16).value=0x2000
    if not k.SetInformationJobObject(job,9,ct.byref(info),ct.sizeof(info)) or not k.AssignProcessToJobObject(job,int(process._handle)):
        err=ct.get_last_error();k.CloseHandle(job);raise ct.WinError(err)
    return k,job

class HyMT:
    def __init__(self):
        if not installed():raise FileNotFoundError('local translator')
        self.key=secrets.token_hex(32)
        self.job=None
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));self.port=s.getsockname()[1]
        env={k:v for k,v in os.environ.items() if not k.startswith(('LLAMA_','HF_'))}
        env['LLAMA_API_KEY']=self.key
        cmd=[str(EXE),'-m',str(MODEL),'--host','127.0.0.1','--port',str(self.port),
             '--offline','--no-webui','--no-slots','--log-disable','--no-warmup',
             '--device','Vulkan0','-ngl','all','--parallel','1','-t','4','-c','2048',
             '--cache-ram','0','--no-cache-prompt']
        self.process=subprocess.Popen(cmd,cwd=EXE.parent,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            self.job=lifetime(self.process)
            deadline=time.monotonic()+35
            while time.monotonic()<deadline and self.process.poll() is None:
                try:
                    if self.call('/health',timeout=.6).get('status')=='ok':
                        if self.call('/v1/models',timeout=1).get('data'):return
                except (OSError,http.client.HTTPException,ValueError):pass
                time.sleep(.055)
            raise RuntimeError('model unavailable: '+str(self.process.poll()))
        except BaseException:
            self.close();raise
    def call(self,path,payload=None,timeout=14):
        if self.process.poll() is not None:raise RuntimeError('translator closed')
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=timeout)
        try:
            headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'}
            body=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
            c.request('GET' if body is None else 'POST',path,body,headers)
            r=c.getresponse()
            if r.status!=200:raise ValueError(r.status)
            return json.loads(r.read(131072))
        finally:c.close()
    def part(self,text):
        prompt='将以下聊天消息翻译为自然的日语口语，使用朋友之间的随意语气。只输出译文，不要额外解释：\n\n'+text
        data=self.call('/v1/chat/completions',dict(messages=[dict(role='user',content=prompt)],
                temperature=0,repeat_penalty=1.03,max_tokens=min(800,40+len(text)*3),stream=False))
        choice=data['choices'][0]
        out=choice['message']['content'].strip()
        if not out or choice['finish_reason']=='length' or len(out)>max(36,len(text)*4):
            raise ValueError('unusable translation')
        return out
    def close(self):
        if self.job:
            k,j=self.job;self.job=None;k.CloseHandle(j)
        if self.process.poll() is None:
            try:self.process.wait(.6)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(2)
