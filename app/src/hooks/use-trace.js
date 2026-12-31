import {useEffect,useRef,useState} from "react"
import {api} from "@/lib/api"

// Keyed by task in the parent. Only fetch new events, even for long chapters.
export function useTrace(book,task){
 const [view,update]=useState({events:[]})
 const cursor=useRef(0)
 useEffect(()=>{
 let cancelled=false
 api('trace?'+new URLSearchParams({id:book,task:task.id,since:cursor.current})).then(data=>{
 if(cancelled)return
 cursor.current=data.events.at(-1)?.id??cursor.current
 update(old=>({...old,...data,events:old.events.concat(data.events),error:false}))
 }).catch(()=>{if(!cancelled)update(old=>({...old,error:true}))})
 return ()=>{cancelled=true}
 },[book,task.id,task.seq])
 return view
}
