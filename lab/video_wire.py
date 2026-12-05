"""Bounded experimental JPEG-over-UDP protocol (not RTP/WebRTC)."""
import struct
import zlib
MAGIC=b'NGV1';REPORT=b'NGR1';ACK=b'NGA1'
HEADER=struct.Struct('!4s8sBIIIHHIIQf')
ACK_HEADER=struct.Struct('!4s8sBIQ')
CHUNK=1200-HEADER.size
PORTS={1:5005,2:5006,3:5010}

def fragments(token,stream,seq,index,first_packet,jpeg,stamp,rate):
    count=(len(jpeg)+CHUNK-1)//CHUNK;crc=zlib.crc32(jpeg)
    if len(token)!=8 or stream not in PORTS or not 0<len(jpeg)<=150000:raise ValueError('Invalid video frame')
    for part in range(count):
        yield HEADER.pack(MAGIC,token,stream,seq,index,first_packet+part,part,count,len(jpeg),crc,stamp,rate)+jpeg[part*CHUNK:(part+1)*CHUNK]

def parse(raw,token,stream):
    if len(raw)<HEADER.size or len(raw)>1200:raise ValueError('Invalid video datagram size')
    magic,tok,s,seq,index,packet,part,count,size,crc,stamp,rate=HEADER.unpack_from(raw)
    if magic!=MAGIC or tok!=token or s!=stream or index>=96 or not 0<size<=150000 or count!=(size+CHUNK-1)//CHUNK or part>=count or not 0<rate<=10:raise ValueError('Invalid video datagram')
    payload=raw[HEADER.size:]
    if len(payload)!=min(CHUNK,size-part*CHUNK):raise ValueError('Invalid fragment length')
    return dict(seq=seq,index=index,packet=packet,part=part,count=count,size=size,crc=crc,stamp=stamp,rate=rate,payload=payload)
