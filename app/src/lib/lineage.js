import {safe} from "./format"
import {Flag,Compass,BookOpen,PenLine,ScanText,Layers,Database,FileText,Sparkles} from "lucide-react"
export const kinds={
 start:['起点','#64748b',Flag],plan:['规划','#0eaf82',Compass],context:['设定','#4285ef',BookOpen],writing:['写作','#7557ed',PenLine],style:['文风','#8b5cf6',Sparkles],review:['审校','#ed4875',ScanText],revision:['修订','#e9722a',Layers],memory:['记忆','#079aa1',Database],product:['产物','#e89613',FileText]
}
export const relations={handoff:['交接','#606be7'],use:['输入','#11ab88'],review:['核验','#f15c78'],result:['产出','#f0a32c']}
function kind(r){
 if(r.role==='记忆管理员')return 'memory'
 if(r.role==='文风润色师')return 'style'
 if(r.role==='主笔作家')return r.label==='撰写正文'?'writing':'revision'
 if(/审|复盘/.test(r.label))return 'review'
 if(/角色|世界观/.test(r.role))return 'context'
 return r.n===0&&r.role==='总导演'?'start':'plan'
}
function text(v){
 if(v==null)return ''
 if(Array.isArray(v))return v.map(text).filter(Boolean).join('、')
 if(typeof v==='object')return Object.values(v).map(text).filter(Boolean).join(' · ')
 return String(v)
}
const names={facts:'事实依据',knowledge:'人物认知',hooks:'待回收伏笔',edges:'关系变化',reader:'读者已知',time:'故事时间',event:'剧情事件',issues:'审校意见',checks:'核验记录',summary:'故事梗概',ending:'结局方向',style:'写作风格'}
export function graphData(list,all,active){
 const nodes=[],edges=[],columns=[],byId=new Map(all.map(r=>[r.id,r])),depths=new Map()
 const add=(id,col,data)=>{
 const node={id,type:'storyTask',data,position:{x:col*263,y:0},width:198,height:116}
 nodes.push(node);(columns[col]??=[]).push(node)
 }
 const connect=(source,target,relation)=>{
 const [label,color]=relations[relation]
 edges.push({id:source+'-'+target,source,target,label,style:{stroke:color,strokeWidth:1.6},labelStyle:{fill:color,fontSize:11,fontWeight:600},labelBgStyle:{fill:'#f5f7fb'},labelBgPadding:[2,1],markerEnd:{type:'arrowclosed',color,width:15,height:15},animated:target===String(active?.id)&&active?.state==='运行中'})
 }

 const addTask=(r,col,external=false)=>{
 const obj=safe(r.output,r.output)
 const summary=text(obj?.note||obj?.summary||obj?.event||obj?.场景||obj).slice(0,112)
 add(String(r.id),col,{kind:external?'start':kind(r),title:external?(r.n?'第'+r.n+'章记忆':'全书规划'):r.label,subtitle:summary||r.goal,task:r,active:r.id===active?.id})
 depths.set(r.id,col)
 }
 for(const r of list){
 const parents=safe(r.deps,[]).map(id=>byId.get(id)).filter(Boolean)
 for(const p of parents)if(!depths.has(p.id))addTask(p,0,true)
 const col=Math.max(0,...parents.map(p=>(depths.get(p.id)??-1)+1))
 addTask(r,col)
 for(const p of parents)connect(String(p.id),String(r.id),kind(r)==='review'?'review':p.n!==r.n?'use':'handoff')
 }
 // Expand actual structured properties into leaf nodes without inventing intermediate calls.
 // Input slots are backed by the task's stored input manifest, including for legacy books.
 const first=list[0]
 if(first?.n&&depths.get(first.id)>0){
 const manifest=safe(first.inputs)
 for(const key of ['世界观','人物','本章计划','正式记忆']){
 if(!(key in manifest))continue
 const id=first.id+'@'+key
 add(id,0,{kind:key==='正式记忆'?'memory':'context',title:key,subtitle:first.label+' · '+manifest[key]+' 字符',task:first,input:key})
 connect(id,String(first.id),'use')
 }
 }
 const leaves=[]
 for(const r of list){
 if(r.state!=='完成')continue
 const obj=safe(r.output)
 for(const [key,value] of Object.entries(obj)){
 if(!text(value)||!Object.hasOwn(names,key))continue
 if(!['memory','start'].includes(kind(r))&&!['issues','checks'].includes(key))continue
 leaves.push({r,key,value})
 }
 }
 for(const {r,key,value} of leaves){
 const id=r.id+':'+key
 add(id,depths.get(r.id)+1,{kind:'product',title:names[key],subtitle:text(value).slice(0,120),task:r,field:key})
 connect(String(r.id),id,'result')
 }
 columns.forEach(col=>{
 const step=col.length===2?195:140
 col.forEach((node,index)=>{node.position.y=(index-(col.length-1)/2)*step})
 })
 return {nodes,edges}
}
