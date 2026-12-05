"""Experimental JPEG-v2 datagrams; distinct from legacy video protocol."""
import struct,zlib,json,math
from .video_wire import PORTS
MAGIC=b'NGC2';REPORT=b'NCR2';HELLO=b'NCH2';CONTROL=b'NCC2';ACK=b'NCA2'
HEADER=struct.Struct('!4s8sBBIIIHHIIQf');ACK_HEADER=struct.Struct('!4s8sBIQ');CHUNK=1200-HEADER.size

def wire_size(size):return size+((size+CHUNK-1)//CHUNK)*(HEADER.size+66)
def fragments(token,stream,quality,seq,index,first_packet,jpeg,stamp,rate):
 if len(token)!=8 or stream not in PORTS or quality not in range(4) or not 0<=index<96 or not 0<len(jpeg)<=150000:raise ValueError('Invalid frame')
 count=(len(jpeg)+CHUNK-1)//CHUNK;crc=zlib.crc32(jpeg)
 for part in range(count):yield HEADER.pack(MAGIC,token,stream,quality,seq,index,first_packet+part,part,count,len(jpeg),crc,stamp,rate)+jpeg[part*CHUNK:(part+1)*CHUNK]
def parse(raw,token,stream):
 if not HEADER.size<len(raw)<=1200:raise ValueError('Invalid datagram size')
 magic,tok,s,q,seq,index,packet,part,count,size,crc,stamp,rate=HEADER.unpack_from(raw)
 if magic!=MAGIC or tok!=token or s!=stream or q>3 or index>=96 or packet>250000 or seq>20000 or not 0<size<=150000 or count!=(size+CHUNK-1)//CHUNK or part>=count or not math.isfinite(rate) or not 0<rate<=10:raise ValueError('Invalid datagram')
 payload=raw[HEADER.size:]
 if len(payload)!=min(CHUNK,size-part*CHUNK):raise ValueError('Invalid fragment')
 return dict(seq=seq,index=index,quality=q,packet=packet,part=part,count=count,size=size,crc=crc,stamp=stamp,rate=rate,payload=payload)
def message(kind,token,stream,value):
 raw=kind+token+bytes([stream])+json.dumps(value,separators=(',',':'),allow_nan=False).encode()
 if len(raw)>4096:raise ValueError('Oversized control')
 return raw
def unpack(raw,kind,token,stream):
 if not 13<len(raw)<=4096 or raw[:13]!=kind+token+bytes([stream]):raise ValueError('Wrong control identity')
 value=json.loads(raw[13:])
 if not isinstance(value,dict):raise ValueError('Control object required')
 return value
