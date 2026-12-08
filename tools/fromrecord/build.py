"""Blue Eyes, from melody.py, as Valve Finder MusicXML (concert pitch, trumpet octave)."""
from melody import M, SECTIONS, LAST
from g2 import length
STEP={'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
KEY={'B':-1}   # F major
def parse(n):
    s=n[0]; i=1; alt=0
    while i<len(n) and n[i] in '#b': alt+= 1 if n[i]=='#' else -1; i+=1
    return s,alt,int(n[i:])+1   # trumpet octave: one up
SINGLE={1:('eighth',0),2:('quarter',0),3:('quarter',1),4:('half',0),6:('half',1),8:('whole',0),12:('whole',1),9:None}
def pieces(L):
    out=[]
    for v in (12,8,6,4,3,2,1):
        while L>=v: out.append(v); L-=v
    return out
# lay notes into a per-measure event list, carrying ties over bar lines
ev={m:[] for m in range(1,LAST+1)}
for m,notes in M.items():
    for k,L,n in notes:
        mm,kk,rem,first=m,k,L,True
        while rem>0:
            room=length(mm)-kk; take=min(rem,room)
            ev[mm].append((kk,take,n,not first,rem>take))
            rem-=take; first=False; mm+=1; kk=0
DIV=24  # per eighth (48 per quarter)
xml=['<?xml version="1.0" encoding="UTF-8"?>','<score-partwise version="4.0">',
 '  <work><work-title>Blue Eyes</work-title></work>',
 '  <identification><creator type="composer">Elton John and Gary Osborne</creator><encoding><software>Valve Finder</software></encoding></identification>',
 '  <part-list><score-part id="P1"><part-name>Trumpet</part-name></score-part></part-list>','  <part id="P1">']
prev_len=None
for m in range(1,LAST+1):
    xml.append(f'    <measure number="{m}">')
    attrs=[]
    if m==1: attrs.append('<divisions>48</divisions><key><fifths>-1</fifths><mode>major</mode></key>')
    if length(m)!=prev_len: attrs.append(f'<time><beats>{length(m)}</beats><beat-type>8</beat-type></time>')
    if m==1: attrs.append('<clef><sign>G</sign><line>2</line></clef>')
    if attrs: xml.append('      <attributes>'+''.join(attrs)+'</attributes>')
    prev_len=length(m)
    if m==1: xml.append('      <direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><beat-unit-dot /><per-minute>71</per-minute></metronome></direction-type><sound tempo="107" /></direction>')
    if m in SECTIONS: xml.append(f'      <direction placement="above"><direction-type><words>{SECTIONS[m]}</words></direction-type></direction>')
    evs=sorted(ev[m]); pos=0; acc={}
    if not evs:
        xml.append(f'      <note><rest measure="yes" /><duration>{length(m)*DIV}</duration><voice>1</voice></note>')
    def rest(L):
        for p in pieces(L):
            t,dot=SINGLE[p]; xml.append(f'      <note><rest /><duration>{p*DIV}</duration><voice>1</voice><type>{t}</type>'+('<dot />' if dot else '')+'</note>')
    for k,L,n,tie_in,tie_out in evs:
        if k>pos: rest(k-pos)
        s,alt,octv=parse(n)
        ps=pieces(L)
        for j,p in enumerate(ps):
            t,dot=SINGLE[p]
            tin = tie_in or j>0; tout = tie_out or j<len(ps)-1
            need = alt!=acc.get((s,octv),KEY.get(s,0))
            accx=''
            if need and not (tin):
                accx={-1:'<accidental>flat</accidental>',1:'<accidental>sharp</accidental>',0:'<accidental>natural</accidental>'}[alt]
                acc[(s,octv)]=alt
            alter=f'<alter>{alt}</alter>' if alt else ''
            ties=('<tie type="stop" />' if tin else '')+('<tie type="start" />' if tout else '')
            nots=('<tied type="stop" />' if tin else '')+('<tied type="start" />' if tout else '')
            xml.append(f'      <note><pitch><step>{s}</step>{alter}<octave>{octv}</octave></pitch><duration>{p*DIV}</duration>{ties}<voice>1</voice><type>{t}</type>'+('<dot />' if dot else '')+accx+(f'<notations>{nots}</notations>' if nots else '')+'</note>')
        pos=k+L
    if evs and pos<length(m): rest(length(m)-pos)
    xml.append('    </measure>')
xml+=['  </part>','</score-partwise>','']
open('Blue Eyes.musicxml','w').write('\n'.join(xml))
# sanity: every measure adds up
import re
for mm in re.findall(r'<measure number="(\d+)">(.*?)</measure>','\n'.join(xml),re.S):
    tot=sum(int(x) for x in re.findall(r'<duration>(\d+)</duration>',mm[1]))
    assert tot==length(int(mm[0]))*DIV, (mm[0],tot)
print('ok, measures:',LAST, 'notes:', sum(1 for l in xml if '<pitch>' in l))
