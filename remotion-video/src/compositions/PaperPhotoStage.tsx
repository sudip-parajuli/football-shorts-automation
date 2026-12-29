import React from 'react';
import {AbsoluteFill,Img,staticFile,useCurrentFrame,useVideoConfig} from 'remotion';
import {fitHeadline} from '../shortLayout';
import style from '../editorialStyle.json';

// Original paper-photo staging. Source photographs stay whole; no fabricated cutout faces.
export const PaperPhotoStage:React.FC<{sources:string[];durationInFrames:number;caption?:string;archive?:boolean;credits?:string[]}> = ({sources,durationInFrames,caption='',archive=true,credits=[]}) => {
  const frame=useCurrentFrame();
  const {width,height}=useVideoConfig();
  const portrait=height>width;
  const photos=[...new Set(sources.filter(Boolean))].slice(0,2);
  const two=photos.length>1;
  const box={left:portrait?70:140,top:portrait?(caption?440:190):290,width:portrait?860:1640,height:portrait?(caption?930:1220):500};
  const measure=(text:string,size:number)=>{
    const context=typeof document==='undefined'?null:document.createElement('canvas').getContext('2d');
    if(!context) return text.length*size*.65;
    context.font=`700 ${size}px "${style.font}"`;
    return context.measureText(text).width;
  };
  const title=fitHeadline(caption,portrait?800:1600,portrait?240:150,measure,portrait?70:70);
  return <AbsoluteFill style={{background:style.paper,color:style.ink,fontFamily:style.font,overflow:'hidden'}}>
    <AbsoluteFill style={{backgroundImage:'radial-gradient(#101b2418 .7px,transparent .7px)',backgroundSize:'7px 7px'}}/>
    <div style={{position:'absolute',left:box.left,top:portrait?160:100,color:style.ink,fontWeight:700,fontSize:title.fontSize,lineHeight:1.12}}>
      {title.lines.map((line,index)=><div key={index}>{line}</div>)}
    </div>
    <div style={{position:'absolute',...box,display:'flex',gap:portrait?26:55,alignItems:'stretch'}}>
      {photos.map((src,index)=>{
        const enter=Math.min(1,Math.max(0,(frame-index*5)/10));
        const eased=1-Math.pow(1-enter,3);
        return <div key={src} style={{position:'relative',flex:1,minWidth:0,padding:portrait?15:22,paddingBottom:portrait?45:50,boxSizing:'border-box',background:'#fffdf5',border:'1px solid #101b2430',boxShadow:'0 16px 30px #101b2430',transform:`translateY(${(1-eased)*28}px) rotate(${two?(index===0?-1.4:1.4):-1}deg)`,opacity:.8+.2*eased}}>
          <div style={{position:'relative',width:'100%',height:'100%',overflow:'hidden',background:'#e7e1d6'}}>
            <Img src={staticFile(src)} style={{position:'absolute',inset:0,width:'100%',height:'100%',objectFit:'cover',filter:'blur(38px) saturate(.6)',opacity:.24,transform:'scale(1.08)'}}/>
            <Img src={staticFile(src)} style={{position:'relative',width:'100%',height:'100%',objectFit:'contain',filter:archive?'saturate(.84) contrast(1.04)':'none'}}/>
          </div>
        </div>;
      })}
    </div>
    {!credits.length && <div style={{position:'absolute',left:box.left,bottom:portrait?450:190,fontSize:24,letterSpacing:3,color:'#526569'}}>{archive?'ARCHIVE / CONTEXT PHOTO':'CONTEXT PHOTO — NOT MATCH FOOTAGE'}</div>}
    {credits.length>0 && <div style={{position:'absolute',left:box.left,top:portrait?1430:805,width:portrait?840:1600,fontSize:portrait?25:22,lineHeight:1.08,color:style.ink,overflowWrap:'anywhere'}}>
      {credits.map((credit,index)=><div key={index}>{index===0?'CONTEXT PHOTO · ':''}{credit}</div>)}
    </div>}
    <div style={{position:'absolute',left:box.left,right:portrait?160:140,bottom:portrait?200:35,height:3,background:'#101b2420'}}><div style={{width:`${Math.min(1,frame/Math.max(1,durationInFrames-1))*100}%`,height:3,background:style.ink}}/></div>
  </AbsoluteFill>;
};
