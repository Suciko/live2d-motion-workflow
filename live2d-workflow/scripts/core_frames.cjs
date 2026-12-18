/* Optional still-pose preview. Supply a trusted, local Cubism Core for Web.
 * This is a small software rasterizer for standard normal-blend ArtMeshes.
 * It doesn't implement the Cubism framework, expressions, physics or time.
 */
'use strict';
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const {PNG}=require('pngjs');
const [corePath,modelPath,dest,...numbers]=process.argv.slice(2);
function check(v,msg){if(!v)throw new Error(msg)}
check(corePath && modelPath && dest,'通过 face_grid.py --core 使用');
const [left,bottom,right,top,W]=numbers.map(Number);
const H=Math.max(2,Math.round(W*(top-bottom)/(right-left)/2)*2);
check(Number.isInteger(W)&&W>=64&&W<=2048&&H<=3072&&right>left&&top>bottom,'取景或尺寸错误');
const readJSON=file=>JSON.parse(fs.readFileSync(file,'utf8').replace(/^\uFEFF/,''));
const root=fs.realpathSync(path.dirname(modelPath));
const files=readJSON(modelPath).FileReferences;
function asset(file){
 const resolved=fs.realpathSync(path.resolve(root,file)),rel=path.relative(root,resolved);
 check(!path.isAbsolute(rel)&&rel!=='..'&&!rel.startsWith('..'+path.sep),'资源不在模型目录内');
 return fs.readFileSync(resolved)
}
// Core is executable code. Only the caller-specified local file is loaded.
const context={require,process,console,WebAssembly,ArrayBuffer,Uint8Array,TextDecoder,TextEncoder,
 setTimeout,clearTimeout,atob,btoa,__dirname:path.dirname(path.resolve(corePath)),module:{exports:{}},exports:{}};
context.global=context;
vm.runInNewContext(fs.readFileSync(corePath,'utf8'),context,{filename:'Cubism Core'});
const core=context.Live2DCubismCore||context.module.exports;
function run(){
 const bytes=asset(files.Moc);
 const moc=core.Moc.fromArrayBuffer(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
 check(moc,'无法读入 MOC3，请检查 Core 版本');
 const model=core.Model.fromMoc(moc);
 try{
  model.update();
  const p=model.parameters,d=model.drawables,ppu=model.canvasinfo.PixelsPerUnit;
  check(ppu>0,'无效的像素比例');
  const textures=files.Textures.map(name=>{
   let tex=PNG.sync.read(asset(name));
   for(let i=0;i<tex.data.length;i+=4)for(let n=0;n<3;n++)tex.data[i+n]=Math.round(tex.data[i+n]*tex.data[i+3]/255);
   return tex
  });
  const total=W*H,output=new Float32Array(4*total),scratch=new Float32Array(total);
  const color=new PNG({width:W,height:H}),all=Array.from({length:d.count},(_,i)=>i);
  const xy=all.map(i=>new Float64Array(d.vertexPositions[i].length));
  const z0=all.map(i=>Float32Array.from(d.vertexPositions[i]));
  const orient=(pos,a,b,c)=>(pos[b*2]-pos[a*2])*(pos[c*2+1]-pos[a*2+1])-(pos[b*2+1]-pos[a*2+1])*(pos[c*2]-pos[a*2]);
  const issues={},hasSpecial=new Set(),visited=new Int32Array(total);let batch=0;
  function draw(i,mask,clipped,invert,poseName){
   const op=d.opacities[i];if(op<.001)return;
   const tex=textures[d.textureIndices[i]],uv=d.vertexUvs[i],ids=d.indices[i],v=d.vertexPositions[i],loc=xy[i];
   check(tex,'缺少图集');
   if(d.constantFlags[i]&3)hasSpecial.add(d.ids[i]);
   const rgba=tex.data,tw=tex.width,th=tex.height;
   for(let j=0;j<v.length;j+=2){
    loc[j]=(v[j]*ppu-left)*W/(right-left);
    loc[j+1]=(top-v[j+1]*ppu)*H/(top-bottom);
    check(Number.isFinite(loc[j]+loc[j+1]),'非有限顶点');
   }
   const flag=++batch;
   for(let z=0;z<ids.length;z+=3){
    const ai=ids[z],bi=ids[z+1],ci=ids[z+2],a=ai*2,b=bi*2,c=ci*2;
    const x=loc[a],y=loc[a+1],bx=loc[b]-x,by=loc[b+1]-y,cx=loc[c]-x,cy=loc[c+1]-y;
    const l=Math.max(0,Math.ceil(Math.min(x,loc[b],loc[c])-.5)),r=Math.min(W-1,Math.floor(Math.max(x,loc[b],loc[c])-.5));
    const t=Math.max(0,Math.ceil(Math.min(y,loc[b+1],loc[c+1])-.5)),bt=Math.min(H-1,Math.floor(Math.max(y,loc[b+1],loc[c+1])-.5));
    if(l>r||t>bt)continue;
    const det=bx*cy-cx*by;
    if(!mask&&orient(z0[i],ai,bi,ci)*orient(v,ai,bi,ci)<-1e-16){
      let f=issues[poseName]??={};f[d.ids[i]]=(f[d.ids[i]]||0)+1
    }
    if(Math.abs(det)<1e-9)continue;
    for(let j=t;j<=bt;j++)for(let k=l;k<=r;k++){
      const s=j*W+k;if(visited[s]===flag)continue;
      const u=((k+.5-x)*cy-(j+.5-y)*cx)/det,g=((j+.5-y)*bx-(k+.5-x)*by)/det,h=1-u-g;
      if(Math.min(u,g,h)<-1e-6)continue;
      visited[s]=flag;
      let weight=op;
      if(clipped)weight*=invert?1-scratch[s]:scratch[s];
      if(weight<.001)continue;
      const fx=Math.max(0,Math.min(tw-1,(h*uv[a]+u*uv[b]+g*uv[c])*tw-.5)),
            fy=Math.max(0,Math.min(th-1,(1-h*uv[a+1]-u*uv[b+1]-g*uv[c+1])*th-.5));
      const xx=Math.floor(fx),yy=Math.floor(fy),tx=fx-xx,ty=fy-yy;
      const q1=4*(yy*tw+xx),q2=xx<tw-1?q1+4:q1,row=yy<th-1?4*tw:0;
      const w1=(1-tx)*(1-ty)*weight/255,w2=tx*(1-ty)*weight/255,w3=(1-tx)*ty*weight/255,w4=tx*ty*weight/255;
      const alpha=rgba[q1+3]*w1+rgba[q2+3]*w2+rgba[q1+row+3]*w3+rgba[q2+row+3]*w4;
      if(alpha<=.0001)continue;
      if(mask){scratch[s]=alpha+(1-alpha)*scratch[s];continue}
      for(let n=0;n<3;n++){
       let c0=rgba[q1+n]*w1+rgba[q2+n]*w2+rgba[q1+row+n]*w3+rgba[q2+row+n]*w4;
       c0*=d.multiplyColors?.[4*i+n]??1;c0+=(d.screenColors?.[4*i+n]??0)*(alpha-c0);
       output[4*s+n]=c0+(1-alpha)*output[4*s+n]
      }
      output[4*s+3]=alpha+(1-alpha)*output[4*s+3]
    }
   }
  }
  const poses=readJSON(path.join(dest,'poses.json')),folder=path.join(dest,'frames'),log={};
  fs.mkdirSync(folder);
  let frame=0;
  for(const [pose,values] of Object.entries(poses)){
    p.values.set(p.defaultValues);
    for(const [name,v] of Object.entries(values)){
      const k=p.ids.indexOf(name);check(k>=0&&v>=p.minimumValues[k]-1e-5&&v<=p.maximumValues[k]+1e-5,'参数范围不符 '+name);
      p.values[k]=v
    }
    model.update();output.fill(0);
    const order=model.renderOrders||d.renderOrders;check(order,'缺少绘制顺序');all.sort((a,b)=>order[a]-order[b]);
    for(const i of all){
      if(d.opacities[i]<.001)continue;
      const masks=d.masks[i];
      if(masks.length){
        scratch.fill(0);for(const j of masks)draw(j,true,false,false,pose)
      }
      draw(i,false,masks.length>0,Boolean(d.constantFlags[i]&8),pose)
    }
    for(let s=0;s<total;s++){
      const a=output[s*4+3];
      for(let n=0;n<3;n++)color.data[s*4+n]=a>0?Math.min(255,Math.round(255*output[s*4+n]/a)):0;
      color.data[s*4+3]=Math.min(255,Math.round(a*255))
    }
    const file=String(frame++).padStart(5,'0')+'.png';log[file]=pose;
    fs.writeFileSync(path.join(folder,file),PNG.sync.write(color,{deflateLevel:3,filterType:0}))
  }
  fs.writeFileSync(path.join(folder,'frames.json'),JSON.stringify(log,null,2));
  fs.writeFileSync(path.join(dest,'geometry.json'),JSON.stringify({poses:frame,possible_flips_in_roi:issues,approximate_blend:[...hasSpecial]},null,2));
  console.log('Core 姿势',frame,'疑似翻面姿势',Object.keys(issues).length,'非标准混合层',hasSpecial.size)
 }finally{model.release();moc._release()}
}
let tries=0;
(function boot(){try{core.Version.csmGetVersion()}catch(e){if(tries++<200){setTimeout(boot,30);return}console.error(e.message);process.exitCode=1;return}try{run()}catch(error){console.error(error.stack?.slice(-1400));process.exitCode=1}})()

