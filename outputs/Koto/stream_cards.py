"""Readable descriptions from QQ's cached accessibility labels. Never open an attachment."""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit

@dataclass(frozen=True)
class Card:
    kind:str
    title:str=''
    detail:str=''
    badge:str=''
    raw:str=''

SIZE=re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*([KMGT]i?B|字节|B)(?![A-Za-z])',re.I)
TIME=re.compile(r'(?:昨天|前天|今天|星期[一二三四五六日]|周[一二三四五六日]|(?:\d{4}[-/年])?\d{1,2}[-/月]\d{1,2}日?)?\s*(?:上午|下午|晚上)?\s*\d{1,2}:\d{2}(?::\d{2})?')
URL=re.compile(r"""https?://[^\s<>"，。！？、；「」『』【】（）“”]+""",re.I)

def addresses(text):
    found={}
    for match in URL.finditer(text):
        value=match[0].rstrip('.,')
        for left,right in [('(',')'),('[',']')]:
            while value.endswith(right) and value.count(right)>value.count(left):
                value=value[:-1]
        found[value]=None
    return tuple(found)
EXT=re.compile(r'\.([a-z0-9]{1,8})$',re.I)
VIDEO={'mp4','mov','m4v','mkv','webm','avi','flv','3gp','wmv','mpg','mpeg','ts'}
AUDIO={'mp3','m4a','wav','aac','ogg','flac','wma','opus','amr'}
PHOTO={'png','jpg','jpeg','gif','bmp','webp','heic','avif','tiff'}
TYPES={
    '视频':('视频','视频消息','播放视频','视频文件','短视频'),
    '语音消息':('语音','语音消息','语音条','播放语音'),
    '视频通话':('视频通话','视频通话已结束'),
    '语音通话':('语音通话','语音通话已结束'),
    '聊天记录':('聊天记录','转发的聊天记录','合并转发','查看聊天记录','查看完整聊天记录'),
    '红包':('红包','QQ红包','领取红包','查看红包'),
    '转账':('转账','QQ转账','转账记录'),
    '位置分享':('位置','地理位置','分享位置','位置共享','地图'),
    '联系人名片':('名片','个人名片','推荐联系人','联系人名片'),
    '群名片':('推荐群聊','群名片','群聊邀请'),
    '小程序':('小程序','QQ小程序','微信小程序'),
    '群公告':('群公告','查看公告'),
    '投票':('投票','群投票'),
    '音乐分享':('音乐','QQ音乐','音乐分享'),
    '表情':('表情','表情包','动画表情','动态表情','贴纸'),
    '文件':('文件','文件消息','离线文件','群文件','接收文件'),
    '引用回复':('引用','引用消息','回复消息','查看原消息'),
    '链接':('网页链接','链接','分享链接','打开链接'),
}
TAGS={v:k for k,vs in TYPES.items() for v in vs}
EVENTS=(('撤回消息',r'撤回了?一条消息|消息已撤回'),('拍一拍',r'拍了拍|戳了戳|戳一戳'),
        ('群成员变动',r'加入了?群聊|退出了?群聊|移出群聊|加入了?本群|邀请.+加入'),
        ('群管理通知',r'禁言|管理员|群主已|群名称已'),('通话记录',r'未接听|对方已取消|通话时长'))
UNKNOWN=Card('未识别的消息','QQ 未提供类型或内容')

def file_kind(ext):
    if ext in VIDEO:return '视频'
    if ext in AUDIO:return '音频文件'
    if ext in PHOTO:return '图片文件'
    if ext in ('zip','rar','7z','tar','gz','xz'):return '压缩包'
    if ext in ('pdf','doc','docx','txt','pptx','ppt','xls','xlsx','md','rtf'):return '文档'
    return '文件'

def classify(nodes,has_picture=False,system=False):
    # Only explicit structural labels, a dedicated attachment row or a real
    # URL can take precedence over ordinary authored text.
    labels=[];texts=[];images=0;links=0;buttons=0
    for n in nodes:
        t=n.CachedControlType
        if t==50006:images+=1
        if t==50005:links+=1
        if t==50000:buttons+=1
        if t not in (50000,50005,50006,50020,50026):continue
        value=(n.CachedName or '').replace('\ufffc','').strip()
        if not value:continue
        if t in (50020,50005):texts.append(value)
        else:labels.append(value)
    if system and texts and TIME.fullmatch(texts[0]):texts=texts[1:]
    tags=[s.strip('[]【】 ') for s in labels]
    tags.extend(t[1:-1] for t in texts if re.fullmatch(r'\[[^\]]{1,15}\]|【[^】]{1,15}】',t))
    if images or buttons:tags+=texts
    elif len(texts)>1:tags.extend(v for v in texts if v in ('聊天记录','查看聊天记录','合并转发','QQ红包','QQ小程序','微信小程序'))
    kind=next((TAGS[t] for t in tags if t in TAGS),'')
    body=''.join(texts)
    joined=' '.join(dict.fromkeys(texts+labels))
    if system:
        for event,pattern in EVENTS:
            if re.search(pattern,joined):return Card(event,joined[:220],raw=joined)
    if any(re.fullmatch(r'.{1,80}的聊天记录',x) for x in texts+labels) and (len(texts)>1 or labels):
        kind='聊天记录'
    if kind=='聊天记录':
        lines=[v for v in texts+labels if v not in TAGS]
        return Card(kind,lines[0][:110] if lines else '合并转发', ' · '.join(lines[1:4])[:160],raw='\n'.join(lines))
    # QQ often splits the filename in the middle of a word or suffix.
    size=SIZE.search(joined)
    size_text=(size[1]+' '+size[2].upper()) if size else ''
    pieces=[]
    for t in texts:
        if SIZE.match(t) or re.fullmatch(r'\d{1,3}\s*%|下载|已下载|已过期|打开|另存为|播放|正在下载|发送中|已接收',t):continue
        if t.strip('[]【】 ') in TAGS:continue
        pieces.append(t)
    filename=''.join(pieces)
    if size and SIZE.search(filename):filename=SIZE.split(filename,maxsplit=1)[0].strip()
    ext=EXT.search(filename)
    if not ext:
        for label in labels:
            if EXT.search(label) and not URL.search(label):
                filename=label;ext=EXT.search(label);break
    if ext and not URL.search(filename):
        suffix=ext[1].lower()
        if ((size and (len(texts)>1 or images or labels or buttons)) or kind=='文件'
                or (suffix in VIDEO|AUDIO and (images or buttons or labels))):
            kind=file_kind(suffix)
            status=next((x for x in ('已过期','下载失败','发送失败','已下载','已接收') if x in joined),'')
            if not status:status=next((x for x in texts+labels if re.fullmatch(r'(?:上传中|下载中|发送中)?\s*\d{1,3}\s*%',x)),'')
            detail=' · '.join(x for x in (size_text,status) if x)
            return Card(kind,filename[:320],detail,suffix.upper(),filename)
    if kind=='视频' or ('播放' in labels and images and size):
        duration=next((t for t in texts+labels if TIME.fullmatch(t)),'')
        return Card('视频',filename if filename!=duration else '', ' · '.join(filter(None,(duration,size_text))),'MP4' if ext and ext[1].lower()=='mp4' else '')
    if kind=='文件' or (size and len(texts)>1 and not URL.search(joined) and any('下载' in t or '已过期' in t for t in texts)):
        return Card('文件',filename[:260],size_text,raw=filename)
    if kind=='表情' and has_picture:kind=''
    if kind and kind!='链接':
        extra=[t for t in texts+labels if t.strip('[]【】 ') not in TAGS and t not in ('打开','查看详情')]
        return Card(kind,' · '.join(extra)[:180],raw='\n'.join(extra))
    urls=addresses(joined)
    if urls and (URL.fullmatch(body) or links or system or kind=='链接' or len(texts)>1 and any(URL.fullmatch(v) for v in texts)):
        if len(urls)>1:
            caption=' '.join(t for t in texts if not URL.fullmatch(t)).strip()
            return Card('链接',caption[:200] or f'{len(urls)} 个链接',' · '.join(urls)[:200],'URL','\n'.join(urls))
        raw=urls[0]
        try:domain=urlsplit(raw).hostname or ''
        except ValueError:domain=''
        caption=' '.join(t for t in texts if not URL.fullmatch(t)).strip()
        title=caption or domain or raw
        return Card('链接',title[:200],domain if caption and domain else raw[:200],'URL',raw)
    if kind=='链接':return Card(kind,joined[:180],raw=joined)
    if not system and (body or has_picture):return None
    if links:return Card('链接',joined[:180],raw=joined)
    if images:
        return Card('图文消息' if joined else '图片消息',joined[:180] or 'QQ 未提供图片预览',raw=joined)
    if buttons:return Card('互动卡片',joined[:180] or 'QQ 未提供按钮名称',raw=joined)
    if joined:return Card('系统提示' if system else '消息卡片',joined[:220],raw=joined)
    return UNKNOWN
