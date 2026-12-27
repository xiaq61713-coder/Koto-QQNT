"""Local OPUS translation. No telemetry, files or external translation requests."""
from pathlib import Path
import sys, json, re, functools
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'lib'))
HAN=re.compile(r'[\u3400-\u9fff]')
PROTECTED=re.compile(r'(https?://[^\s，。！？]+|[\U0001F000-\U0001FAFF\u2600-\u27bf\uFE0F\u200D]+|\[[^\]\n]{1,12}\])')
GREETING={'你好':'こんにちは','您好':'こんにちは','等我一下':'ちょっと待ってね','稍等':'少し待ってね','收到':'了解です','哈哈':'笑','哈哈哈':'笑','我到了':'着いたよ','晚安':'おやすみ','早上好':'おはよう','辛苦了':'お疲れさま','谢谢':'ありがとう','没关系':'大丈夫だよ','好的':'わかった','好哒':'うん！','在吗':'今いる？'}
class LocalJA:
    def __init__(self):
        import ctranslate2 as ct
        import sentencepiece as sp
        path=BASE/'model'
        self.src=sp.SentencePieceProcessor(model_proto=(path/'source.spm').read_bytes())
        self.tgt=sp.SentencePieceProcessor(model_proto=(path/'target.spm').read_bytes())
        self.vocab=json.loads((path/'shared_vocabulary.json').read_text('utf-8'))
        self.model=ct.Translator(str(path),device='cpu',compute_type='int8',intra_threads=4,inter_threads=1)
    def part(self,text):
        if not HAN.search(text):return text
        if text.strip() in GREETING:return GREETING[text.strip()]
        pieces=self.src.encode(text)
        out=[]
        for start in range(0,len(pieces),170):
            # This CT2 export lists Japanese pieces only. Pass Chinese source IDs via the
            # corresponding vocabulary slots to preserve the original encoder indices.
            toks=[self.vocab[i] for i in pieces[start:start+170]]+['</s>']
            res=self.model.translate_batch([toks],beam_size=3,max_decoding_length=min(375,22+3*len(toks)),repetition_penalty=1.08)[0]
            decoded=self.tgt.decode(res.hypotheses[0]).strip()
            if not decoded:raise ValueError('empty result')
            out.append(decoded.replace('?','？').replace('!','！'))
        return ''.join(out)
    @functools.lru_cache(maxsize=256)
    def translate(self,text):
        lines=[]
        for line in text.splitlines():
            parts=PROTECTED.split(line)
            lines.append(''.join(s if j%2 else self.part(s) for j,s in enumerate(parts)))
        return '\n'.join(lines).strip()
