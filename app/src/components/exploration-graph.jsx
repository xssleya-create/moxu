import '@xyflow/react/dist/style.css'
import {ReactFlow,Position,Handle,MiniMap,Background,Panel,useViewport,useReactFlow} from '@xyflow/react'
import {useEffect,useMemo,useState} from 'react'
import {Minus,Plus,Scan,LocateFixed,ChevronDown} from 'lucide-react'
import {StoryGraph} from './story-graph'
import {graphData,kinds,relations} from '@/lib/lineage'

function Card({data}){
 const {task,active,field,input,title,subtitle}=data
 const [label,color,Icon]=kinds[data.kind]
 return <div className={'node '+(active?'chosen':'')} style={{'--tone':color}} title={title+' · '+subtitle}>
 <Handle type="target" position={Position.Left}/>
 <div className="node-head"><i><Icon/></i><strong>{title}</strong><small>{label}</small></div>
 <div className="excerpt">{subtitle}</div>
 <div className="node-meta"><span data-state={task.state}>{input?'输入项':field?'已生成':task.state}</span>{input?'上下文':task.role}<small>#{task.id}</small></div>
 <Handle type="source" position={Position.Right}/>
 </div>
}
const nodeTypes={storyTask:Card}
const fit={padding:.1,maxZoom:1.2}
function Tools({current,layout,count}){
 const graph=useReactFlow(),{zoom}=useViewport()
 const [legend,show]=useState(true)
 function focus(value){
 const p=graph.getNode(String(current))?.position
 if(p)graph.setCenter(p.x+99,p.y+58,{zoom:value,duration:0})
 }
 useEffect(()=>{
 if(layout==='detail')return
 const raf=setTimeout(()=>{
 if(layout==='map')graph.fitView(fit)
 else focus(.92)
 },65)
 return ()=>clearTimeout(raf)
 },[layout,layout==='map'?count:current])
 return <>
 <Panel position="top-left" className="legend">
 <button className="collapse" onClick={()=>show(!legend)} title="切换图例"><ChevronDown/>{!legend&&'图例'}</button>
 {legend&&<><div>{Object.values(kinds).map(([label,color,Icon])=><span key={label}><i style={{background:color}}><Icon/></i>{label}</span>)}</div>
 <div>{Object.values(relations).map(([label,color])=><span key={label}><b style={{background:color}}/>{label}</span>)}</div></>}
 </Panel>
 <Panel position="bottom-left" className="zoom">
 <button aria-label="放大" onClick={()=>graph.zoomIn()}><Plus/></button>
 <button aria-label="缩小" onClick={()=>graph.zoomOut()}><Minus/></button>
 <button title="适应画布" onClick={()=>graph.fitView(fit)}><Scan/></button>
 <button title="定位当前任务" onClick={()=>focus(1)}><LocateFixed/></button>
 <button title="恢复原始大小" onClick={()=>focus(1)}>{Math.round(zoom*100)}%</button></Panel>
 </>
}
export function Graph({list,ts,t,select,story,read,layout}){
 const {nodes,edges}=useMemo(()=>graphData(list,ts,t),[list,ts,t])
 if(story)return <StoryGraph story={story} read={read}/>
 if(!nodes.length)return <p className="empty">正在准备编排任务…</p>
 return <div className="canvas">
 <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} minZoom={.08} maxZoom={2.2} forceColorMode="light"
 nodesConnectable={false} nodesDraggable={false} deleteKeyCode={null} fitView fitViewOptions={fit}
 onNodeClick={(_,node)=>select(node.data.task,node.data.input?"input:"+node.data.input:node.data.field)}
 onNodeDoubleClick={(_,node)=>select(node.data.task,node.data.input?"input:"+node.data.input:node.data.field)}>
 <Background color="#c8cfdc" gap={14} size={1}/>
 <MiniMap pannable zoomable maskColor="rgba(182,191,212,.29)" nodeColor={n=>kinds[n.data.kind][1]} nodeBorderRadius={5}/>
 <Tools current={t?.id} count={nodes.length} layout={layout}/>
 </ReactFlow>
 </div>
}
