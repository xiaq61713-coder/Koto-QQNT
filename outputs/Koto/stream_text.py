"""Keep the original QQ text intact. Only pass conversational text to translation."""
from functools import lru_cache
import re
from dataclasses import replace
from translate_local import HAN,GREETING

# QQ usually emits a separate text run or U+2005 after a mention. Prefer
# these boundaries to splitting on ASCII space (a display name may contain one).
AT=re.compile(r'[@＠]')
PLAIN_NAME=re.compile(r'[^\s＠@，。！？、；：,;:!?\u200b\u200c\u2060]+')
END=re.compile(r'[\u2005\u200b\u2060\u3000\u00a0]')
LOCK=re.compile(r"""(?:https?://|www\.)[^\s，。！？、]+|[a-zA-Z0-9_.%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}|[\U0001F000-\U0001FAFF\u2600-\u27bf\uFE0F\u200D]+|\[[^\]\n]{1,20}\]|[@＠]""",re.I)
KANA=re.compile('[ぁ-んァ-ヶ]')
CN=re.compile(r'[这们吗么说话谁为还现过没时让给点个发你哪来见两开别处对饭机爱经谢请刚间样]')

def text_runs(runs):
    parts=[s for s in runs if s]
    full=''.join(parts)
    text=full.strip()
    if not AT.search(text) or len(parts)<2:return text,()
    offset=len(full.lstrip())-len(full)
    endings=[]
    for i,s in enumerate(parts):
        chunk=s.strip()
        pos=offset+len(s)-len(s.lstrip())
        offset+=len(s)
        if not chunk or chunk[0] not in '@＠':continue
        if len(chunk)==1 and i+2<len(parts):
            chunk+=parts[i+1].rstrip()
        if len(chunk)<2 or AT.search(chunk,1) or END.search(chunk):continue
        end=pos+len(chunk)
        if end<len(text) and not re.search(r'[，。！？、；：,;:!?]',chunk):
            endings.append((pos,end))
    return text,tuple(endings)

def resolve_members(rows,sidebar=()):
    """Use the longest actual participant name, only in the current conversation."""
    if not any(AT.search(m.src) for m in rows):return rows
    members={m.sender.strip() for m in rows if not m.anonymous and m.sender not in ('QQ','群成员','我')}
    members.update(sidebar)
    names=sorted((n for n in members if n and len(n)<=64),key=len,reverse=True)
    result=[]
    for m in rows:
        spans=dict(m.mentions)
        for mark in AT.finditer(m.src):
            start=mark.start()
            if start and m.src[start-1].isascii() and m.src[start-1].isalnum():continue
            for nickname in names:
                if not m.src.startswith(nickname,start+1):continue
                end=start+1+len(nickname)
                if (end<len(m.src) and nickname[-1].isascii() and nickname[-1].isalnum()
                        and m.src[end].isascii() and m.src[end].isalnum()):continue
                # An explicit separate QQ mention run wins over a partial prefix.
                if start in spans and end<spans[start] and not re.search(r'\s',m.src[start:spans[start]]):break
                spans[start]=end;break
        hints=tuple(sorted(spans.items()))
        result.append(replace(m,mentions=hints) if hints!=m.mentions else m)
    return tuple(result)

# For pasted or flattened text QQ sometimes exposes neither a mention run nor
# a spacer. Split only at a recognizable start of a following clause.
_CLAUSE=re.compile(r'(?:你们?|咱们?|我们?|大家|今晚|明[天晚早]|今天|昨天|后天|等下|现在|刚刚|是不是|可以|能不能|怎么|为什么|什么时候|几点|在哪|在不在|在吗|来不来|要不要|吃了吗|谢谢|你好|麻烦|快来|帮我|别忘|记得|请问|请你|这[个次把局]|那[个边]|发一|稍等|等我|晚上|上午|下午|看一下|收到|好的|晚安|早上好)')
def plain_end(text,start,stop):
    token=text[start:stop]
    if not token:return start
    if token.startswith('全体成员'):return start+4
    if token.startswith('所有人'):return start+3
    latin=re.match(r'[a-zA-Z0-9_.-]+',token)
    if latin and latin.end()<len(token) and HAN.search(token[latin.end():]):
        return start+latin.end()
    if len(token)>=4:
        clause=_CLAUSE.search(token,2)
        if clause and (clause.end()-clause.start()>1 or len(token)-clause.end()>=2):
            return start+clause.start()
    return stop

def raw(key):
    return key if isinstance(key,str) else key[0]

@lru_cache(maxsize=1152)
def pieces(key):
    text=raw(key)
    hints={} if isinstance(key,str) else dict(key[1])
    segments=[];i=0
    while i<len(text):
        match=LOCK.search(text,i)
        if not match:
            segments.append((False,text[i:]));break
        start,end=match.span()
        if start>i:segments.append((False,text[i:start]))
        if match.group() in ('@','＠'):
            boundary=hints.get(start)
            if boundary is None:
                token=PLAIN_NAME.match(text,end)
                stop=END.search(text,end,end+65)
                if stop and not re.search(r'[@＠\n，。！？,!?]',text[end:stop.start()]):
                    boundary=stop.start()
                elif token:
                    boundary=plain_end(text,end,token.end())
            if boundary and end<boundary<=len(text):end=boundary
        segments.append((True,text[start:end]))
        i=end
    return tuple(segments)

def chinese(s):
    return bool(HAN.search(s) and (not KANA.search(s) or CN.search(s)))

@lru_cache(maxsize=1152)
def needs(key):
    return bool(key and len(raw(key))<=600 and any(not lock and chinese(s) for lock,s in pieces(key)))

CHAT={**GREETING,
    '和':'と','还有':'それと','在不在':'今いる？','在嘛':'今いる？','人呢':'どこ行ったの？','人呐':'どこ行ったの？',
    '干嘛呢':'何してるの？','在干嘛':'何してるの？','在干啥':'何してるの？','你在干嘛':'何してるの？',
    '等下':'ちょっと待って','等会':'ちょっと待って','等一下':'ちょっと待って','等我':'待ってて',
    '我马上到':'もうすぐ着くよ','快到了':'もうすぐ着くよ','我快到了':'もうすぐ着くよ',
    '我在路上了':'今向かってるよ','我在路上':'今向かってるよ','我出门了':'今家を出たよ',
    '不用等我':'待たなくていいよ','你们先吃吧':'先に食べててね','我到了':'着いたよ',
    '没事':'大丈夫だよ','没事没事':'大丈夫、大丈夫','没问题':'問題ないよ','没关系':'大丈夫だよ',
    '可以啊':'いいよ','行吧':'まあ、いいか','好吧':'そっか','知道了':'わかった','懂了':'なるほど',
    '真的吗':'本当？','真的假的':'マジで？','真的假的啊':'マジで？','为啥':'なんで？','咋了':'どうしたの？',
    '啥意思':'どういうこと？','什么意思':'どういう意味？','啥情况':'どういう状況？','怎么了':'どうしたの？',
    '笑死':'めっちゃ笑った','笑死了':'めっちゃ笑った','笑死我了':'笑いすぎて死ぬかと思った',
    '绷不住了':'もう笑いをこらえられない','无语':'言葉が出ない','无语了':'もう何も言えない',
    '我服了':'もう参ったよ','我也是服了':'ほんとにもう、参ったよ','服了':'参ったな',
    '太离谱了':'さすがにありえないよ','离谱':'ありえない','绝了':'やばいね','牛逼':'すげえ',
    '牛啊':'すごいじゃん','好家伙':'おいおい','我靠':'うわっ','卧槽':'マジかよ','救命':'助けて',
    '不至于吧':'そこまでじゃないでしょ？','算了':'もういいや','算了吧':'やめとこう',
    '好困':'眠い','我先睡了':'先に寝るね','早点睡':'早く寝てね','晚安啦':'おやすみ',
    '上号':'ログインして','上号吗':'ゲームやる？','开黑吗':'一緒にゲームしない？','开黑':'一緒にゲームする',
    '来一把':'一戦やろう','来一局':'一戦やろう','再来一把':'もう一戦やろう','我下了':'もう落ちるね',
    '我先下了':'先に落ちるね','我先撤了':'先に抜けるね','打完这把就下':'この試合が終わったら落ちるね',
    '下次一定':'次こそは！','收到收到':'了解、了解','辛苦啦':'お疲れさま','谢啦':'ありがとね',
    '你吃了吗':'もうご飯食べた？','吃了吗':'もうご飯食べた？','不用谢':'どういたしまして','不客气':'どういたしまして',
    '我还以为你已经睡了':'もう寝てるかと思ったよ','你先别急':'ちょっと落ち着いて',
}

def familiar(text):
    core=text.rstrip('，、,。.!！?？~～…')
    suffix=text[len(core):].translate(str.maketrans(',!?~','、！？～'))
    answer=CHAT.get(core)
    if not answer and re.fullmatch('哈{2,}',core):answer='笑' if len(core)<4 else 'www'
    if not answer:
        q=re.fullmatch(r'(今天晚上|今晚|明天晚上|明晚|今天|明天)?(还)?几点开黑',core)
        if q:
            day={'今天晚上':'今夜','今晚':'今夜','明天晚上':'明日の夜','明晚':'明日の夜','今天':'今日','明天':'明日'}.get(q[1],'')
            answer=day+('も' if day and q[2] else '')+'何時から一緒にゲームする？'
    if not answer:
        q=re.fullmatch(r'(今天|明天|今晚|明晚|下午|晚上)?(还)?去不去',core)
        if q:
            day={'今天':'今日','明天':'明日','今晚':'今夜','明晚':'明日の夜','下午':'午後','晚上':'夜'}.get(q[1],'')
            answer=day+('は' if day else '')+'行く？ 行かない？'
    if not answer:return None
    if suffix and answer[-1]==suffix[0]:suffix=suffix[1:]
    return answer+suffix

def normalize(s):
    # Expand ambiguous game shorthand only in a complete gaming construction.
    s=re.sub(r'(?:这[把局]打完|打完这[把局])(?:我)?就下(?:了|线)?(?=$|[\s,，。!！?？、])', '这局游戏打完我就下线',s)
    s=re.sub(r'(?:等我)?把这[局把]打完',lambda m:('等我' if m[0].startswith('等我') else '')+'打完这局游戏',s)
    s=re.sub(r'(?:一起)?开黑(?=吗|嘛|不|啊|吧|呀|[？?！!，。]|$)','一起组队玩游戏',s)
    s=s.replace('学校门口','校门口')
    return s

def render(key,translate=None):
    out=[]
    for locked,chunk in pieces(key):
        if locked or not chinese(chunk):
            out.append(chunk);continue
        prefix=re.match(r'^[\s，。！？、；：,;:!?]+',chunk)
        if prefix:
            out.append(prefix[0]);chunk=chunk[prefix.end():]
        core=chunk.strip()
        result=familiar(core)
        if result is None:
            clauses=re.split(r'([，,。！？!?]\s*)',core)
            if len(clauses)>1 and all(familiar(t) for t in clauses[::2] if t):
                translated=[]
                for i,t in enumerate(clauses):
                    part=familiar(t) if i%2==0 and t else t.translate(str.maketrans('，!?','、！？'))
                    if i%2 and part and translated and translated[-1].endswith(part[0]):part=part[1:]
                    translated.append(part)
                result=''.join(translated)
            elif translate is None:return None
            else:result=translate(normalize(core))
        out.append(chunk[:len(chunk)-len(chunk.lstrip())]+result+chunk[len(chunk.rstrip()):])
    return ''.join(out)
