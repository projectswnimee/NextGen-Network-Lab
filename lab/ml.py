"""Portable JSON forest inference: no pickle, numpy or sklearn on the controller."""
import json
import math
from pathlib import Path
from .features import FEATURES

class Predictor:
    def __init__(self,path,allow_fixture=False):
        self.model=json.loads(Path(path).read_text(encoding='utf-8'))
        m=self.model
        if m.get('format')!='nextgen_rtt_forest_v1' or m.get('features')!=FEATURES or (m.get('fixture') is not False and not (allow_fixture and m.get('fixture') is True)):
            raise ValueError('Unapproved model format/features or fixture model')
        if not 1<=len(m['trees'])<=128:raise ValueError('Invalid forest size')
        for tree in m['trees']:
            size=len(tree['value'])
            if not 1<=size<=4095 or any(len(tree[k])!=size for k in ('left','right','feature','threshold')):raise ValueError('Invalid tree arrays')
            for i in range(size):
                if not math.isfinite(tree['value'][i]) or not math.isfinite(tree['threshold'][i]):raise ValueError('Invalid tree values')
                left,right=tree['left'][i],tree['right'][i]
                if left==-1 and right==-1:continue
                if not (i<left<size and i<right<size and 0<=tree['feature'][i]<len(FEATURES)):raise ValueError('Invalid tree structure')

    def predict(self,row):
        # sklearn trees compare float32 inputs. Match that conversion exactly.
        import struct
        vector=[struct.unpack('f',struct.pack('f',row[k]))[0] for k in FEATURES]
        if not all(math.isfinite(x) and x>=0 for x in vector):raise ValueError('Invalid feature value')
        values=[]
        for tree in self.model['trees']:
            i=0
            while tree['left'][i]!=-1:
                i=tree['left'][i] if vector[tree['feature'][i]]<=tree['threshold'][i] else tree['right'][i]
            values.append(tree['value'][i])
        return max(0,math.expm1(sum(values)/len(values)))
