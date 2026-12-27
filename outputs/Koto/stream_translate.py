"""Chat-only translation and versioned cache. Leave other Koto modes independent."""
from functools import lru_cache
import re,time
from native_view import Translator
from translate_local import LocalJA
from stream_hy import HyMT,installed
from stream_text import render,raw

@lru_cache(maxsize=1024)
def instant(key):
    return render(key)

@lru_cache(maxsize=1024)
def cache_key(key,hy):
    spans='' if isinstance(key,str) else repr(key[1])
    source=raw(key)
    version='chat4' if '@' in source or '＠' in source else 'chat3'
    return version+('-hy:' if hy else '-opus:')+spans+'|'+source

class ChatTranslator(Translator):
    idle_timeout=45
    def __init__(self,cache):
        super().__init__(cache)
        self.hy=installed()
        self.engine='idle'
    def update(self,items,ahead=()):
        keys=tuple(dict.fromkeys([i.query for i in reversed(items)]+list(ahead)))
        if self.wanted!=keys:self.wanted=keys;self.wake.set()
    def get(self,key):
        return instant(key) or self.answers.get(key) or self.cache.get(cache_key(key,self.hy))
    def run(self):
        model=legacy=None
        retry=last=0
        try:
            while not self.halt.is_set():
                self.wake.clear()
                key=next((x for x in self.wanted if x not in self.answers and not self.get(x)),None)
                if key is None:
                    if time.monotonic()-last>=self.idle_timeout:
                        if model:model.close();model=None
                        legacy=None;self.engine='idle'
                    self.cache.flush();self.wake.wait(1);continue
                try:
                    if self.hy and not model and time.monotonic()>retry:
                        self.engine='loading'
                        try:model=HyMT()
                        except Exception:retry=time.monotonic()+120
                    last=time.monotonic()
                    if key not in self.wanted or self.halt.is_set():continue
                    ja=None;primary=False
                    if model:
                        self.engine='hy'
                        try:
                            ja=render(key,model.part)
                            primary=bool(ja and ja!=raw(key))
                        except ValueError:pass
                        except Exception:
                            model.close();model=None;retry=time.monotonic()+60
                    if not primary:
                        self.engine='opus'
                        if not legacy:legacy=LocalJA()
                        ja=render(key,legacy.part)
                    if ja and (primary or not self.hy):self.cache.put(cache_key(key,primary),ja)
                    self.failed=False
                except Exception:ja=''
                last=time.monotonic()
                self.answers[key]=ja or ''
                self.revision+=1
                if len(self.answers)>768:self.answers.pop(next(iter(self.answers)))
        finally:
            if model:model.close()
            self.cache.flush(True)
