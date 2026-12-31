import {safe,num} from "@/lib/format"
import {useTrace} from "@/hooks/use-trace"
import {ChevronRight,CornerDownRight,BookOpen,Check,Clock3,Database,FileInput,FileOutput,GitMerge,MessageSquareText,AudioLines,ShieldCheck,TriangleAlert,Monitor,Cpu,CodeXml} from "lucide-react"
import {Avatar,Status} from "./ui/agent"
import {Output} from "./ui/output"
const time=stamp=>new Date(stamp*1000).toLocaleTimeString('zh-CN',{hour12:false})
const clip=value=>{
 if(value==null||value===''||Array.isArray(value)&&!value.length)return "无"
 if(typeof value==='object'&&!Object.keys(value).length)return "无"
 return (typeof value==='string'?value:JSON.stringify(value)).replace(/\s+/g,' ').slice(0,150)
}
function Row({icon:Icon,label,hint,stamp,children,color='blue',ok=false}){
 return <details className={'event '+color}>
 <summary><ChevronRight/><Icon/><b>{label}</b><span>{hint}</span>{stamp&&<time>{time(stamp)}</time>}{ok&&<Check/>}</summary>
 <div className="payload">{children}</div>
 </details>
}
function Evidence({value}){
 return <pre>{typeof value==='string'?value||'（空）':JSON.stringify(value,null,2)}</pre>
}
function LinkRow({task,select,next=false}){
 return <Row icon={next?FileOutput:GitMerge} color="purple" label={next?'交接给':'接收自'} hint={'#'+task.id+'　'+task.role+' · '+task.label} stamp={next?task.started:task.ended} ok={task.state==='完成'}>
 <button onClick={()=>select(task)}><CornerDownRight/>查看会话 #{task.id}</button>
 <Evidence value={safe(task.output,task.output)}/>
 </Row>
}
function reference(name,task,ts,x){
 // Older books have no input snapshots. Only show clearly labelled related records.
 if(name==='作者设定')return ['作品配置',Object.fromEntries(Object.entries(x.settings).filter(([k])=>!['url','model','limit','mode'].includes(k)))]
 if(name==='本章')return ['会话所属章节',task.n]
 const labels={'全书方向':'故事构思','人物':'人物小传','世界观':'世界规则','细纲':'章节细纲','候选非事实':'角色抉择','候选正文':'主笔作家','本章正文':'主笔作家','待修原稿':'主笔作家','待润色正文':'文风润色师','故事原稿':'文风润色师','保真问题':'文风润色师','前文结尾':'主笔作家','本章计划':'卷章规划','后续计划非事实':'卷章规划','此前计划':'卷章规划','上次状态':'记忆管理员'}
 const n=name==='上次状态'||name==='前文结尾'?task.n-1:task.n
 const before=ts.filter(v=>v.id<task.id&&v.state==='完成')
 if(['正式记忆','远期事件','全书事件'].includes(name))return ['此前已完成的记忆任务',before.filter(v=>v.role==='记忆管理员'&&v.n<n).map(v=>({章:v.n,事件:safe(v.output).event}))]
 const key=labels[name]
 if(!key)return null
 const r=before.findLast(v=>(v.n===n||!v.n)&&(v.role===key||v.label.startsWith(key)))
 if(!r)return null
 let val=safe(r.output,r.output)
 if(key==='卷章规划'&&val.chapters&&name!=='此前计划'){
 const i=n-Number(r.label.match(/\d+/)?.[0]||1)
 if(i<0||i>=val.chapters.length)return null
 val=name==='本章计划'?val.chapters[i]:val.chapters.slice(i+1,i+4)
 }
 return ['#'+r.id+' '+r.label,name==='前文结尾'?String(val).slice(-1200):val]
}
function Material({label,length,trace,t,ts,x}){
 const actual=trace.inputs&&Object.hasOwn(trace.inputs,label)
 const related=trace.inputs===null&&reference(label,t,ts,x)
 const value=actual?trace.inputs[label]:related?.[1]
 return <Row icon={label.includes('记忆')?Database:BookOpen} label={label} hint={num(length)+' 字符　'+(actual?clip(value):related?'关联 · '+clip(value):'')} ok={!!actual}>
 {actual?<Evidence value={value}/>:related?<><small>关联资料 · {related[0]}（原始输入未留存）</small><Evidence value={value}/></>:<small>{trace.inputs===null?'历史会话只保留了该项长度。':trace.error?'读取输入失败':'正在读取…'}</small>}
 </Row>
}
const activity={guard:['机械与证据门',ShieldCheck],gate:['质量门禁',ShieldCheck],review:['审校结论',ShieldCheck],archive_check:['状态归档',Database],context:['上下文裁剪',BookOpen],commit:['章节入稿',Database],error:['执行异常',TriangleAlert]}
export function Transcript({t,x,ts,pane,scroll,select,field}){
 const usage=safe(t.usage),trace=useTrace(x.id,t),online=x.settings.mode==='在线'
 const incoming=safe(t.deps,[]).map(id=>ts.find(row=>row.id===id)).filter(Boolean)
 const outgoing=ts.filter(r=>safe(r.deps,[]).includes(t.id))
 const frames=trace.events.filter(e=>e.kind==='delta'||e.kind==='replace')
 const stats=[['输入',usage.prompt_tokens],['缓存',usage.prompt_cache_hit_tokens??usage.prompt_tokens_details?.cached_tokens],['输出',usage.completion_tokens]]
 const inputField=field?.startsWith('input:')?field.slice(6):null
 const cost=usage.peak_cny!=null?'高峰价估算 ¥'+usage.peak_cny:usage.cost!=null?'费用 '+usage.cost:online?'费用未知':'不计费'
 const seq=ts.filter(v=>v.id<=t.id&&v.n===t.n&&v.label===t.label).length
 const duration=Math.max(0,(t.ended||Date.now()/1000)-t.started)
 return <>
 <div className="tracebar"><Avatar role={t.role}/><b>{t.role} · {t.label}</b><span>#{t.id}</span><span>{t.model||x.settings.model}</span>
 <div className="metrics">{stats.map(([name,v])=><span key={name} title={name+' tokens'}>{name} <b>{v==null?'—':num(v)}</b></span>)}<span><Clock3/>{duration.toFixed(1)}s</span></div></div>
 <div ref={pane} onScroll={scroll} className="paper transcript">
 {field&&<div className="highlight">{inputField?<><b>{inputField} · {trace.inputs?'输入快照':'关联资料'}</b><Evidence value={trace.inputs?.[inputField]??reference(inputField,t,ts,x)?.[1]??'没有原始输入记录'}/></>:<><b>选中产物</b><Output v={{[field]:safe(t.output)[field]}}/></>}</div>}
 <div className="instruction">{t.goal.split('返回')[0]||t.label}</div>
 <div className="stamp">{online?'在线调用':'离线演示'} · 第 {seq} 次执行 · {time(t.started)}</div>
 {trace.error&&<p className="warn">执行明细暂时无法读取，当前显示任务记录。</p>}
 {trace.inputs===null&&<div className="legacy">历史会话 · 原始输入和增量片段未保存，可展开查看关联产物。</div>}
 {incoming.map(r=><LinkRow key={r.id} task={r} select={select}/>)}
 <Row icon={FileInput} label="任务指令" hint={t.goal} stamp={t.started}><Evidence value={t.goal}/></Row>
 {Object.entries(safe(t.inputs)).map(([label,length])=><Material key={label} {...{label,length,trace,t,ts,x}}/>)}
 <Row icon={online?Cpu:Monitor} label={online?'模型调用':'本地演示'} color="green" hint={(t.model||x.settings.model)+'　·　'+t.state+'　·　'+cost} stamp={t.started}>
 <div>任务编号 #{t.id}　{t.state}　{duration.toFixed(2)} 秒　{cost}</div>
 {trace.events[0]?.kind==='start'&&<Evidence value={trace.events[0].data}/>}
 {Object.keys(usage).length>0?<Evidence value={usage}/>:<small>{online?'尚无用量回执':'离线样例没有模型用量。'}</small>}
 </Row>
 {frames.length>0&&<Row icon={AudioLines} label={online?'输出增量':'样例分段'} color="green" hint={frames.length+' 段 · '+num(t.output.length)+' 字符'} stamp={frames.at(-1).at}>
 {frames.map((e,i)=><div className="frame" key={e.id}><small>{time(e.at)} · {e.kind==='replace'?'格式整理':'片段 '+(i+1)}</small><pre>{e.data}</pre></div>)}</Row>}
 {t.ended&&<Row icon={CodeXml} label="执行回执" hint={t.state+' · '+(usage.finish||t.label)} stamp={t.ended} ok={t.state==='完成'}><Evidence value={t.output}/></Row>}
 {trace.events.filter(e=>activity[e.kind]).map(e=>{
 const [title,Icon]=activity[e.kind],bad=e.kind==='error'||e.data?.问题?.length||e.data?.阻断?.length||e.data?.忽略?.length
 return <Row key={e.id} icon={Icon} label={title} color={bad?'red':'green'} hint={clip(e.data)} stamp={e.at} ok={!bad}><Evidence value={e.data}/></Row>
 })}
 {outgoing.map(r=><LinkRow key={r.id} task={r} select={select} next/>)}
 <div className="output-head"><MessageSquareText/>执行输出<small>{t.state}</small><Status t={t}/></div>
 <div className={t.role==='主笔作家'?'prose':'stream'}><Output v={safe(t.output,t.output)||'等待输出…'}/>{t.state==='运行中'&&<i className="cursor"/>}</div>
 </div></>
}
