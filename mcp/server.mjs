import {readFileSync,realpathSync,statSync} from 'node:fs';
import {join,isAbsolute,basename,win32,dirname,resolve} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createConnection} from 'node:net';
import {createInterface} from 'node:readline';
// Standard MCP over stdio. No API key is accepted or handled by this process.
const here=dirname(fileURLToPath(import.meta.url));
const payload=dirname(here);
// A previously registered server follows the launcher's version pointer after an update.
if(/^app-\d\.\d\.\d$/.test(basename(payload))){
  const top=dirname(payload);
  const v=readFileSync(join(top,'active-version.txt'),'utf8').trim();
  if(!/^\d\.\d\.\d$/.test(v))throw Error('Invalid active version');
  const target=resolve(top,'app-'+v,'mcp','server.mjs');
  if(target!==fileURLToPath(import.meta.url)){
    await import(pathToFileURL(target).href);
    process.exitCode=0;
  }else await serve();
}else await serve();
async function serve(){
const folder=process.argv[3];
if(process.argv[2]!=='--folder'||!folder||!isAbsolute(folder)||folder.startsWith('\\\\')||folder.startsWith('//')||!statSync(folder).isDirectory()){
  console.error('Usage: node server.mjs --folder <absolute local folder>');process.exit(2);
}
const root=realpathSync.native(folder);
const state=join(process.env.LOCALAPPDATA,'CLIPDrop','mcp.json');
const formats=['svg','psd','clip','tiff'];
const tools=[
 {name:'clip_drop_status',description:'Connect after the user clicks MCP接続. Read connection and latest MCP job status.',inputSchema:{type:'object',properties:{},additionalProperties:false}},
 {name:'clip_drop_convert',description:'Ask for approval in CLIP Drop to submit a flattened manga page to OpenAI. Costs apply. Call clip_drop_status for results. Do not retry automatically.',
  inputSchema:{type:'object',properties:{file:{type:'string',description:'Image filename directly inside the configured folder.'},formats:{type:'array',items:{type:'string',enum:formats},minItems:1,maxItems:4,uniqueItems:true}},required:['file','formats'],additionalProperties:false}}
];
const versions=['2025-11-25','2025-06-18','2025-03-26','2024-11-05'];
let socket,reply,ready=false,initialized=false;
function ask(payload){
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{socket?.destroy();reject(Error())},120000);
    reply=v=>{clearTimeout(timer);reply=null;v?resolve(v):reject(Error())};
    socket.write(JSON.stringify(payload)+'\n');
  });
}
async function bridge(name,args){
  if(!socket||socket.destroyed){
    if(name!=='clip_drop_status')throw Error();
    const {port,token}=JSON.parse(readFileSync(state,'utf8'));
    if(!Number.isInteger(port)||port<1024||port>65535||!/^[a-f0-9]{64}$/.test(token))throw Error();
    const client=socket=createConnection({host:'127.0.0.1',port});
    client.on('error',()=>client.destroy());
    client.on('close',()=>{if(socket===client){reply?.();socket=null}});
    createInterface({input:client}).on('line',s=>{
      if(socket!==client)return;
      try{reply?.(JSON.parse(s))}catch{client.destroy()}
    });
    return ask({token,folder:root});
  }
  return ask({name,args});
}
const result=(text,isError=false)=>({content:[{type:'text',text}],isError});
async function handle({method,params={}}){
  if(method==='initialize'){
    initialized=true;
    return {protocolVersion:versions.includes(params.protocolVersion)?params.protocolVersion:versions[0],
            capabilities:{tools:{listChanged:false}},serverInfo:{name:'clip-drop',version:'1.0.1'}};
  }
  if(method==='ping')return {};
  if(!ready)throw -32600;
  if(method==='tools/list')return {tools};
  if(method!=='tools/call')throw -32601;
  const {name,arguments:a={}}=params;
  if(!tools.some(x=>x.name===name)||!a||typeof a!=='object'||Array.isArray(a))throw -32602;
  if(name==='clip_drop_status'&&Object.keys(a).length)throw -32602;
  if(name==='clip_drop_convert'){
    const f=a.file,fmt=a.formats;
    if(Object.keys(a).length!==2||typeof f!=='string'||!f||f!==basename(f)||f!==win32.basename(f)||
       /[:\\/\x00-\x1f]/.test(f)||!Array.isArray(fmt)||!fmt.some(x=>x!=='tiff')||
       new Set(fmt).size!==fmt.length||!fmt.every(x=>formats.includes(x)))throw -32602;
  }
  try{const data=await bridge(name,a);return result(JSON.stringify(data),!data.ok)}
  catch{return result('CLIP DropでOpenAIに接続し、MCP接続を押して clip_drop_status で確認してください。処理中の原稿は自動再送しないでください。',true)}
}
const send=v=>process.stdout.write(JSON.stringify({jsonrpc:'2.0',...v})+'\n');
// Keep reading transport shutdown and cancellation while the GUI waits for approval.
// Only one request can use the local bridge at a time.
const input=createInterface({input:process.stdin,crlfDelay:Infinity});
const pending=new Map();
let active,closed=false,queue=Promise.resolve();
function shutdown(){
  closed=true;
  pending.clear();
  socket?.destroy();
}
input.once('close',shutdown);
process.stdin.once('end',shutdown);
process.stdin.once('close',shutdown);
process.stdin.once('error',shutdown);
process.stdout.once('error',()=>{shutdown();input.close();process.stdin.pause()});
input.on('line',line=>{
  if(closed)return;
  let req;
  try{req=JSON.parse(line)}catch{send({id:null,error:{code:-32700,message:'Parse error'}});return}
  if(req?.jsonrpc!=='2.0'||typeof req.method!=='string'){send({id:null,error:{code:-32600,message:'Invalid Request'}});return}
  if(req.id===undefined){
    if(req.method==='notifications/cancelled'){
      const target=pending.get(req.params?.requestId);
      if(target?.method==='tools/call'){
        pending.delete(target.id);
        if(active===target)socket?.destroy();
      }
    }else if(req.method==='notifications/initialized'){
      queue=queue.then(()=>{if(!closed&&initialized)ready=true});
    }
    return;
  }
  if(pending.has(req.id)){send({id:req.id,error:{code:-32600,message:'Duplicate request id'}});return}
  pending.set(req.id,req);
  queue=queue.then(async()=>{
    if(closed||pending.get(req.id)!==req)return;
    active=req;
    try{
      const result=await handle(req);
      if(!closed&&pending.get(req.id)===req)send({id:req.id,result});
    }catch(code){
      if(!closed&&pending.get(req.id)===req)send({id:req.id,error:{code:Number.isInteger(code)?code:-32603,message:code===-32601?'Method not found':'Invalid request or parameters'}});
    }finally{
      if(pending.get(req.id)===req)pending.delete(req.id);
      active=undefined;
    }
  });
});
}
