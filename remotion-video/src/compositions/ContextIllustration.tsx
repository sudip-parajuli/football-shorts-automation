import React from 'react';

// Original vector explainer art. No copyrighted clip-art service, fake score,
// made-up club crest, or reconstruction of an identifiable match.
export const ContextIllustration:React.FC<{motif?:string; frame:number; accent:string}> = ({motif,frame,accent}) => {
  const reveal=Math.min(1,frame/14);
  const ink='#17343d', green='#246a5a', gold='#dda64c', pale='#dbe9de', cream='#fff8e8';
  if(!motif) return null;
  const ball=(x:number,y:number,r=22)=><g transform={`translate(${x} ${y})`}><circle r={r} fill={cream} stroke={ink} strokeWidth={3}/><path d={`M0 ${-r*.52} L${r*.50} ${-r*.1} L${r*.32} ${r*.53} L${-r*.32} ${r*.53} L${-r*.50} ${-r*.1} Z`} fill={ink}/></g>;
  const pitch=(x:number,y:number,w:number,h:number)=><g>
    <rect x={x} y={y} width={w} height={h} rx={12} fill={green} stroke={ink} strokeWidth={3}/>
    {[1,3,5].map(i=><rect key={i} x={x+w*i/6} y={y+3} width={w/6} height={h-6} fill="#ffffff12"/>)}
    <rect x={x+11} y={y+11} width={w-22} height={h-22} rx={4} fill="none" stroke={cream} strokeWidth={2}/>
    <path d={`M${x+w/2} ${y+11} V${y+h-11} M${x+11} ${y+h*.28} h${w*.17} v${h*.44} h-${w*.17} M${x+w-11} ${y+h*.28} h-${w*.17} v${h*.44} h${w*.17}`} fill="none" stroke={cream} strokeWidth={2}/>
    <circle cx={x+w/2} cy={y+h/2} r={h*.19} stroke={cream} strokeWidth={2} fill="none"/>
  </g>;
  return <svg viewBox="0 0 400 300" style={{width:'100%',height:'100%',overflow:'visible'}} aria-label={`${motif} illustration`}>
    <g stroke={ink} strokeLinecap="round" strokeLinejoin="round" strokeWidth={4} fill="none">
      {motif==='contract' && <>
        <rect x={87} y={30} width={205} height={237} rx={15} fill="#ddcfaa" transform="rotate(-5 190 150)"/>
        <rect x={105} y={23} width={205} height={240} rx={15} fill={cream}/>
        <path d="M127 62 H268 M127 84 H250 M127 110 H275 M127 135 H235" stroke={green} opacity={.6}/>
        <rect x={126} y={153} width={162} height={78} rx={8} stroke={gold} strokeDasharray="8 7"/>
        <path d="M143 204 Q167 161 180 205 T262 192" stroke={accent} strokeWidth={7} strokeDasharray={180} strokeDashoffset={180*(1-reveal)}/>
        <circle cx={301} cy={231} r={31} fill={gold}/><path d="M286 231 l10 11 19-25" stroke={ink} strokeWidth={7}/>
      </>}
      {motif==='trophy' && <>
        <ellipse cx={200} cy={267} rx={112} ry={14} fill="#17343d18" stroke="none"/>
        <path d="M139 46 H261 V118 Q261 176 200 187 Q139 176 139 118 Z" fill={gold}/>
        <path d="M139 73 H95 V108 Q95 155 150 148 M261 73 H305 V108 Q305 155 250 148" stroke={gold} strokeWidth={16}/>
        <path d="M187 182 H213 V227 H251 V248 H149 V227 H187 Z" fill={green}/>
        <circle cx={200} cy={112} r={28} fill={cream} opacity={.55+.45*reveal}/>
        {ball(200,112,17)}<path d="M95 35 l-19-20 M305 35 l19-20 M200 16 V4" stroke={gold} strokeWidth={6}/>
      </>}
      {motif==='calendar' && <>
        <rect x={42} y={50} width={316} height={214} rx={17} fill={cream}/>
        <path d="M43 102 V67 Q43 50 60 50 H340 Q358 50 358 67 V102 Z" fill={green}/>
        <path d="M113 34 V68 M287 34 V68" stroke={ink} strokeWidth={10}/>
        {[0,1,2].flatMap(row=>[0,1,2,3,4].map(col=><rect key={row*5+col} x={65+col*56} y={121+row*43} width={39} height={27} rx={5} fill={row===1&&col===2?gold:pale} stroke="none"/>))}
        <path d="M189 175 l8 8 15-18" stroke={ink} strokeWidth={5} opacity={reveal}/>
        <path d="M56 228 H344" stroke={green} opacity={.4}/>
      </>}
      {motif==='recovery' && <>
        <rect x={67} y={75} width={266} height={175} rx={25} fill={cream}/><path d="M145 75 V54 Q145 42 158 42 H242 Q255 42 255 54 V75" strokeWidth={8}/>
        <circle cx={200} cy={161} r={55} fill={pale} stroke="none"/>
        <path d="M182 117 H218 V143 H244 V179 H218 V205 H182 V179 H156 V143 H182 Z" fill={green} opacity={.6+.4*reveal}/>
      </>}
      {(motif==='passing'||motif==='tactics') && <>
        {pitch(24,44,352,212)}
        {[{x:93,y:111},{x:105,y:201},{x:245,y:93},{x:300,y:201}].map((p,i)=><circle key={i} cx={p.x} cy={p.y} r={15} fill={i<2?gold:'#b9ddcb'} stroke={cream} strokeWidth={3}/>)}
        <path d="M122 194 Q192 168 236 108" stroke={gold} strokeWidth={6} strokeDasharray={160} strokeDashoffset={160*(1-reveal)}/>
        <path d="M218 114 L242 104 L236 130" stroke={gold} strokeWidth={5} opacity={reveal}/>
        {ball(122+106*reveal,194-83*reveal,10)}
      </>}
      {motif==='stadium' && <>
        <ellipse cx={200} cy={152} rx={180} ry={116} fill={pale}/>
        <ellipse cx={200} cy={152} rx={157} ry={94} fill={ink}/>
        <ellipse cx={200} cy={152} rx={135} ry={74} fill={cream}/>
        {Array.from({length:18},(_,i)=>{const a=i*Math.PI/9;return <circle key={i} cx={200+146*Math.cos(a)} cy={152+86*Math.sin(a)} r={5} fill={i%3===0?gold:'#b0c9b8'} stroke="none"/>})}
        {pitch(97,98,206,108)}
        <path d="M56 240 L20 275 M344 240 L380 275" stroke={green} strokeWidth={10}/>
      </>}
      {motif==='host' && <>
        <circle cx={200} cy={143} r={114} fill={pale}/>
        <ellipse cx={200} cy={143} rx={56} ry={114} stroke={green} strokeWidth={3}/>
        <path d="M86 143 H314 M100 89 Q200 122 300 89 M100 197 Q200 164 300 197" stroke={green} strokeWidth={3}/>
        <g transform={`translate(200 ${105-10*(1-reveal)})`}><path d="M0 72 Q-46 18 -34 -3 A36 36 0 0 1 34-3 Q46 18 0 72Z" fill={gold}/><circle cy={8} r={13} fill={cream}/></g>
        <rect x={146} y={235} width={108} height={12} rx={6} fill={green} stroke="none"/>
      </>}
      {motif==='tournament' && <>
        {[0,1,2,3].map(i=><g key={i}><rect x={28} y={29+i*64} width={77} height={42} rx={7} fill={pale}/>{ball(49,50+i*64,10)}<path d={`M105 ${50+i*64} H139 V${82+Math.floor(i/2)*128} H170`} stroke={green}/></g>)}
        {[82,210].map(y=><g key={y}><rect x={170} y={y-21} width={72} height={42} rx={7} fill={cream}/><path d={`M242 ${y} H270 V146 H300`} stroke={green} strokeDasharray={110} strokeDashoffset={110*(1-reveal)}/></g>)}
        <path d="M306 112 H373 V147 Q373 181 340 185 Q306 181 306 147 Z M331 185 H349 V207 H368 V219 H312 V207 H331 Z" fill={gold}/>
        <path d="M306 122 H292 V141 Q292 162 309 162 M373 122 H387 V141 Q387 162 370 162" stroke={gold} strokeWidth={7}/>
      </>}
    </g>
  </svg>;
};
