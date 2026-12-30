import React from 'react';

export const conceptMotifs=['playoff-path','playoff-seeded','playoff-selection','playoff-final','academy-path','academy-staff','academy-value','eligibility-two-paths'];
const ink='#17343d', green='#216356', cream='#fff9e9', paper='#e1ebe2', gold='#e5ad5b';
const Box:React.FC<{x:number;y:number;w:number;h:number;label:string;sub?:string;active?:boolean}>=({x,y,w,h,label,sub,active})=><g>
  <rect x={x} y={y} width={w} height={h} rx={9} fill={active?green:cream} stroke={green} strokeWidth={1.5}/>
  <text x={x+w/2} y={y+h/2+(sub?-3:5)} textAnchor="middle" fontSize={16} fontWeight={750} fill={active?cream:ink}>{label}</text>
  {sub&&<text x={x+w/2} y={y+h/2+14} textAnchor="middle" fontSize={10.5} fontWeight={500} fill={active?cream:green}>{sub}</text>}
</g>;
const Line:React.FC<{d:string}>=({d})=><path d={d} stroke={green} strokeWidth={2.5} fill="none" strokeLinecap="round" strokeLinejoin="round"/>;
const Arrow:React.FC<{x:number;y:number}>=({x,y})=><path d={`M${x-6} ${y-5} l6 6 6 -6`} fill="none" stroke={green} strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round"/>;
const Caption:React.FC<{x:number;y:number;children:React.ReactNode}>=({x,y,children})=><text x={x} y={y} textAnchor="middle" fontSize={11} fontWeight={700} letterSpacing={1.05} fill={green}>{children}</text>;

// All labels explain predicates checked by the story planner. No club badges,
// player identities, results or promised financial amounts are invented.
export const ConceptDiagram:React.FC<{motif:string;frame:number}>=({motif,frame})=>{
  const selected=frame>15;
  const isPlayoff=motif.startsWith('playoff');
  return <svg viewBox="0 0 400 360" style={{width:'100%',height:'100%'}} role="img" aria-label={motif.replaceAll('-',' ')} fontFamily="Arial, sans-serif">
    <rect x={6} y={6} width={388} height={348} rx={18} fill={paper}/>
    {motif==='eligibility-two-paths'?<>
      <Caption x={200} y={32}>ATHLETIC CLUB ELIGIBILITY</Caption>
      <Box x={18} y={68} w={173} h={80} label="Birth" sub="Designated Basque territories" active={!selected}/>
      <Box x={209} y={68} w={173} h={80} label="Training" sub="Basque club academy" active={selected}/>
      <Line d="M104 148 V195 H200 M296 148 V195 H200 V230"/><Arrow x={200} y={230}/>
      <rect x={178} y={179} width={44} height={30} rx={15} fill={gold}/><text x={200} y={199} textAnchor="middle" fontSize={13} fontWeight={800} fill={ink}>OR</text>
      <Box x={40} y={246} w={320} h={72} label="Eligible to play" sub="Either pathway can qualify" active/>
    </>:motif==='playoff-selection'?<>
      <Caption x={200} y={32}>NATIONS LEAGUE PERFORMANCE</Caption>
      <rect x={22} y={51} width={356} height={88} rx={12} fill={cream} stroke={green} strokeWidth={1.5}/>
      <text x={200} y={103} textAnchor="middle" fontSize={40} fontWeight={800} fill={green}>12</text><text x={200} y={123} textAnchor="middle" fontSize={13} fill={ink}>TEAMS EARN PLAY-OFF SLOTS</text>
      {[0,1,2].flatMap(r=>[0,1,2,3].map(c=><g key={`${r}-${c}`}><rect x={33+c*87} y={161+r*35} width={73} height={26} rx={5} fill={selected?cream:green} stroke={green} strokeWidth={1.3}/><circle cx={46+c*87} cy={174+r*35} r={5} fill={gold}/><path d={`M${56+c*87} ${174+r*35} h36`} stroke={selected?green:cream} strokeWidth={2.5}/></g>))}
      <Line d="M200 258 V280"/><Arrow x={200} y={280}/><Box x={48} y={292} w={304} h={43} label="Play-off places" active/>
    </>:motif==='playoff-final'?<>
      <Caption x={200} y={32}>THE LAST QUALIFYING STEP</Caption>
      <Box x={21} y={63} w={165} h={53} label="Winner 1" sub="Semi-final"/>
      <Box x={214} y={63} w={165} h={53} label="Winner 2" sub="Semi-final"/>
      <Line d="M103 116 V152 H297 V116 M200 152 V177"/><Arrow x={200} y={177}/>
      <Box x={48} y={190} w={304} h={64} label="Single-leg final" active={!selected}/>
      <Line d="M200 254 V281"/><Arrow x={200} y={281}/><Box x={48} y={295} w={304} h={39} label="Winner qualifies" active={selected}/>
    </>:isPlayoff ? <>
      <Caption x={200} y={30}>ONE PLAY-OFF PATH</Caption>
      <Caption x={102} y={57}>SEMI-FINAL 1</Caption><Caption x={298} y={57}>SEMI-FINAL 2</Caption>
      <Box x={21} y={69} w={162} h={33} label={motif==='playoff-seeded'?'Rank 1 · host':'Team A'}/>
      <Box x={21} y={109} w={162} h={33} label={motif==='playoff-seeded'?'Rank 4':'Team B'}/>
      <Box x={217} y={69} w={162} h={33} label={motif==='playoff-seeded'?'Rank 2 · host':'Team C'}/>
      <Box x={217} y={109} w={162} h={33} label={motif==='playoff-seeded'?'Rank 3':'Team D'}/>
      <Line d="M102 142 V166 H200 M298 142 V166 H200 V184"/><Arrow x={200} y={184}/>
      <Box x={82} y={197} w={236} h={47} label="Final" sub="Semi-final winners" active={selected}/>
      <Line d="M200 244 V268"/><Arrow x={200} y={268}/>
      <Box x={82} y={282} w={236} h={49} label="Qualifies" sub="Winner of the final" active={!selected}/>
    </>:motif==='academy-staff'?<>
      <Caption x={200} y={31}>PLAYER DEVELOPMENT</Caption>
      <Box x={22} y={52} w={356} h={56} label="Coaches" sub="Build football skills" active={selected}/>
      <Box x={22} y={120} w={356} h={56} label="Scouts" sub="Identify talent"/>
      <Box x={22} y={188} w={356} h={56} label="Analysts" sub="Review performance"/>
      <Line d="M200 244 V270"/><Arrow x={200} y={270}/><Box x={70} y={283} w={260} h={49} label="Senior football" active={!selected}/>
    </>:motif==='academy-value'?<>
      <Caption x={200} y={31}>ACADEMY INVESTMENT</Caption>
      <Box x={62} y={51} w={276} h={64} label="Home-grown players" active/>
      <Line d="M200 115 V145 M101 145 H299 M101 145 V165 M299 145 V165"/><Arrow x={101} y={165}/><Arrow x={299} y={165}/>
      <Box x={20} y={177} w={162} h={90} label="Transfer costs" sub="Potential savings"/>
      <Box x={218} y={177} w={162} h={90} label="Squad strength" sub="Competitiveness"/>
      <Line d="M101 267 V288 H299 V267 M200 288 V303"/>
      <rect x={50} y={306} width={300} height={29} rx={14} fill={gold}/><text x={200} y={325} textAnchor="middle" fontSize={13} fontWeight={700} fill={ink}>LONG-TERM CLUB VALUE</text>
    </>:<>
      <Caption x={200} y={32}>THE DEVELOPMENT PATH</Caption>
      <Box x={56} y={50} w={288} h={58} label="Youth academy" sub="Young football talent" active={!selected}/>
      <Line d="M200 108 V130"/><Arrow x={200} y={130}/>
      <Box x={56} y={143} w={288} h={63} label="Player development" sub="Train and improve"/>
      <Line d="M200 206 V239"/><Arrow x={200} y={239}/>
      <Box x={56} y={252} w={288} h={62} label="First team" sub="A route, not a guarantee" active={selected}/>
    </>}
  </svg>;
};
