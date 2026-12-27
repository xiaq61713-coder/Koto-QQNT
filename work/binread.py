import struct
file=open('outputs/Koto/model/model.bin','rb')
def num(fmt):return struct.unpack('<'+fmt,file.read(struct.calcsize('<'+fmt)))[0]
def name():return file.read(num('H'))[:-1].decode()
def text(s):return struct.pack('<H',len(s)+1)+s.encode()+b'\x00'
def meta():
 n=name();dims=tuple(num('I') for _ in range(num('B')));typ=num('B');size=num('I');return n,dims,typ,size
if __name__=='__main__':
 version=num('I');spec=name();revision=num('I');count=num('I')
 for i in range(count):
    n,shape,t,b=meta()
    if len(shape)>1 and (i<50 or 'embeddings' in n or 'position' in n):print(n,shape,t)
    file.seek(b,1)
 print('aliases',[(name(),name()) for _ in range(num('I'))][:8])
