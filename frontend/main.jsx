import React, {useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Layers, Ticket, MessagesSquare, LogOut, Search, RefreshCw, Users, Sparkles,
  ArrowLeft, ArrowRight, Send, Plus, UserRound, LockKeyhole, Inbox, SlidersHorizontal} from 'lucide-react'
import './app.css'

const guideTest = !!document.querySelector('meta[name=guide-test]')
const key = 'agent-user-token'
sessionStorage.removeItem('it-support-api-key')

function Brand() {
  return <strong className="brand"><Layers/>IT Support{guideTest && ' (guide test)'}</strong>
}

function App() {
  const [token, setToken] = useState(sessionStorage.getItem(key))
  const [error, setError] = useState('')
  function logout(reason = '') {
    sessionStorage.removeItem(key)
    setToken(null)
    setError(reason)
  }
  async function request(path, body) {
    const origin=document.querySelector('meta[name=relay-api]')?.content||''
    const response = await fetch(origin+path, {
      redirect:"error",cache:"no-store",
      method: body ? 'POST' : 'GET',
      headers: {Authorization: 'Bearer ' + token, 'Content-Type':'application/json'},
      body: JSON.stringify(body)
    })
    if (response.status === 401 && sessionStorage.getItem(key) === token)
      logout('Your token is invalid or expired. Please sign in again.')
    const data = await response.json()
    if (!response.ok) throw Error(data.detail || 'Request failed')
    return data
  }
  if (token) return <Workspace request={request} logout={() => logout()}/>
  return <div className="login">
    <form onSubmit={e => {
      e.preventDefault()
      const value = e.target.elements.token.value.trim()
      if (!value) return
      sessionStorage.setItem(key, value)
      setToken(value)
      setError('')
    }}>
      <Brand/>
      <h1>Sign in to your desk</h1>
      <p>{guideTest ? 'Use fictional questions only. Answers come from built-in guides. Chats are stored in the test database.' : 'Access your ticket queue and private support chats.'}</p>
      <label htmlFor="token">User token</label>
      <input id="token" type="password" placeholder="usr_…" required autoComplete="current-password"/>
      {error && <p role="alert">{error}</p>}
      <button className="primary">Sign in <ArrowRight/></button>
      <small><LockKeyhole/> Your token stays in this tab for the session.</small>
      <details><summary>Where do I find my token?</summary>
        {guideTest ? 'The service owner can find RELAY_GUIDE_TOKEN in Render under Environment.' : 'Use the token printed when your account was created. Ask your administrator for a replacement if you lost it.'}
      </details>
    </form>
  </div>
}

function Status({status}) {
  const color = status === 'Resolved' ? 'green' : status === 'Waiting for user' ? 'amber' : 'blue'
  return <span className={'badge '+color}>{status}</span>
}

function Reviews({request}) {
  const dialog = useRef(null)
  const [enabled,enable] = useState(false)
  const [rows,setRows] = useState([])
  const [busy,setBusy] = useState(false)
  const [message,setMessage] = useState('')
  useEffect(()=>{
    request('/auth/status').then(s=>enable(s.reviewer)).catch(()=>enable(false))
  },[])
  if (!enabled) return null
  async function load() {
    if (!dialog.current.open) dialog.current.showModal()
    setBusy(true)
    setMessage('')
    try { setRows(await request('/reviews')) }
    catch(e) { setRows([]); setMessage(e.message) }
    finally { setBusy(false) }
  }
  async function decide(row,approved) {
    setBusy(true)
    try {
      await request('/conversations/'+row.conversation_id+'/approval',{trace_id:row.trace_id,approved})
      setRows(old=>old.filter(item=>item.trace_id!==row.trace_id))
      setMessage((approved?'Approved':'Declined')+' · '+row.action+' · '+row.trace_id)
    } catch(e) { setMessage(e.message) }
    finally { setBusy(false) }
  }
  return <>
    <button onClick={load} disabled={busy}>Reviews</button>
    <dialog className="reviews" ref={dialog} aria-label="Review inbox">
      <div className="row"><h2>Review inbox</h2><button disabled={busy} onClick={load}>Refresh</button>
      <button onClick={()=>dialog.current.close()}>Close</button></div>
      <p role="status">{busy?'Loading…':message}</p>
      {!rows.length&&!busy&&<p>No requests to review.</p>}
      {rows.map(row=><section key={row.trace_id}>
        <strong>{row.action} · Simulation</strong>
        <small>{row.requester} · {row.created_at} UTC</small>
        <p>{row.request}</p>
        <div className="row"><button disabled={busy} onClick={()=>decide(row,false)}>Decline</button>
        <button disabled={busy} className="primary" onClick={()=>decide(row,true)}>Approve simulation</button></div>
      </section>)}
    </dialog>
  </>
}

function Workspace({request, logout}) {
  const [tickets, setTickets] = useState([])
  const [chats, setChats] = useState([])
  const [mode, setMode] = useState('Tickets')
  const [selected, select] = useState('')
  const [query, search] = useState('')
  const [status, filter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [mobile, showDetail] = useState(false)
  const [busy, setBusy] = useState(false)
  const [drafts, setDrafts] = useState({})
  const [revision, refresh] = useState(0)
  const queue = mode === 'Tickets'
  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    request(queue ? '/tickets' : '/conversations').then(rows => {
      if (!active) return
      if (queue) setTickets(rows)
      else setChats(rows.filter(c => !tickets.some(t => t.conversation_id === c.conversation_id)))
    }).catch(e => active && setError(e.message)).finally(() => active && setLoading(false))
    return () => {active = false}
  }, [mode, revision])

  const id = item => item.ticket_id || item.conversation_id
  const rows = (queue ? tickets : chats).filter(row =>
    (!status || row.status === status) &&
    [row.ticket_id,row.summary,row.owner,row.title].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  const item = rows.find(row => id(row) === selected) || (queue ? rows[0] : null)
  const current = item ? id(item) : 'new'
  function open(value) {
    select(value)
    showDetail(true)
  }
  function sent(cid, title) {
    if (queue) {
      setTickets(tickets.map(t => t === item ? {...t, conversation_id:cid} : t))
    } else {
      search('')
      setChats([{conversation_id:cid, title:item?.title || title.slice(0,80)}, ...chats.filter(c => id(c)!==cid)])
      select(cid)
    }
    setDrafts(old => ({...old, [current]:''}))
  }
  return <div className={'desk '+(mobile ? 'detail' : '')}>
    <header>
      <Brand/>
      <nav>{['Tickets','Chats'].map(name =>
        <button key={name} disabled={busy} aria-pressed={mode===name} onClick={()=>{
          if (mode!==name) {setMode(name); select(''); search(''); filter(''); setLoading(true)}
          showDetail(false)
        }}>{name==='Tickets'? <Ticket/>:<MessagesSquare/>}{name}</button>)}</nav>
      <Reviews request={request}/>
      <button onClick={logout} aria-label="Sign out"><LogOut/><span>Sign out</span></button>
    </header>
    <aside>
      <div className="row">
        <h2>{queue?'Ticket queue':'Chats'}</h2><b>{rows.length}</b>
        <button aria-label="Refresh" disabled={busy || loading} onClick={()=>refresh(revision+1)}><RefreshCw/></button>
      </div>
      <div className="search"><Search/><input type="search" value={query} disabled={busy}
        placeholder={queue?'Search tickets…':'Search chats…'} aria-label="Search" onChange={e=>search(e.target.value)}/></div>
      {queue ? <label className="filter"><SlidersHorizontal/><select aria-label="Filter by status" disabled={busy}
        value={status} onChange={e=>filter(e.target.value)}>
        <option value="">All statuses</option>
        {[...new Set(tickets.map(t=>t.status))].map(s=><option key={s}>{s}</option>)}
      </select></label> : <button disabled={busy} onClick={()=>{search('');open('')}}><Plus/> New chat</button>}
      <div className="list">
        {loading ? <p>Loading…</p> : error ? <p role="alert">{error}</p> : rows.map(row =>
          <button key={id(row)} disabled={busy} aria-current={current===id(row)} onClick={()=>open(id(row))}>
            {queue && <div className="row"><code>{row.ticket_id}</code><Status status={row.status}/></div>}
            <strong>{row.summary || row.title}</strong>
            {queue && <small><Users/>{row.owner}</small>}
          </button>)}
        {!loading && !error && !rows.length && <p>{query || status ? 'No matches. Try another filter.' :
          queue ? 'No tickets granted yet. Ask your administrator for access or start a chat.' : 'No saved chats yet.'}</p>}
      </div>
    </aside>
    <main>
      <button className="back" onClick={()=>showDetail(false)} disabled={busy}><ArrowLeft/>{mode}</button>
      {loading || error || (queue && !item) ?
        <div className="empty"><Inbox/>{loading?'Loading…':error || 'No ticket selected'}
          {error && <button onClick={()=>refresh(revision+1)}>Retry</button>}</div> :
        <Thread key={current} item={item} request={request} sent={sent} busy={busy} setBusy={setBusy}
          draft={drafts[current] || ''} edit={value=>setDrafts(old=>({...old,[current]:value}))}/>}
    </main>
  </div>
}

function Thread({item, request, sent, busy, setBusy, draft, edit}) {
  const ticket = item?.ticket_id
  const cid = item?.conversation_id
  const [messages, setMessages] = useState([])
  const [approval, setApproval] = useState(null)
  const [ratings, setRatings] = useState({})
  const [history, setHistory] = useState(cid ? 'loading' : '')
  const [error, setError] = useState('')
  const scroll = useRef()
  const input = useRef()
  useEffect(()=>{
    if (history !== 'loading') return
    let active = true
    request('/conversations/'+cid).then(data=>{
      if (active) {setMessages(data.messages); setApproval(data.approval_required); setHistory('')}
    }).catch(e=>active && setHistory(e.message))
    return ()=>{active=false}
  }, [history, cid])
  useEffect(()=>{scroll.current.scrollTop=scroll.current.scrollHeight}, [messages,busy])
  async function rate(trace_id, thumbs) {
    try {
      await request('/feedback', {trace_id, thumbs})
      setRatings(old=>({...old,[trace_id]:thumbs}))
      setError('')
    } catch (e) {setError(e.message)}
  }
  async function decide(approved) {
    if(busy) return
    setBusy(true)
    setError('')
    try {
      const result = await request('/conversations/'+cid+'/approval', {trace_id:approval.trace_id,approved})
      setApproval(null)
      setMessages(old=>[...old,{role:'assistant',content:result.reply,trace_id:result.trace_id}])
    } catch(e) {setError(e.message)}
    finally {setBusy(false)}
  }
  async function send(e) {
    e.preventDefault()
    const message = draft.trim()
    if (!message || busy || history) return
    setError('')
    setBusy(true)
    try {
      const result = await request('/chat', ticket ? {ticket_id:ticket,message} : {conversation_id:cid,message})
      setApproval(result.approval_required)
      setMessages([...messages,{role:'user',content:message},...(result.approval_required?[]:[
        {role:'assistant',content:result.reply,sources:result.sources,trace_id:result.trace_id}])])
      sent(result.conversation_id,message)
    } catch (e) {setError(e.message)}
    finally {setBusy(false)}
  }
  return <>
    <section>
      {ticket && <div className="row"><Ticket/><code>{ticket}</code><Status status={item.status}/></div>}
      <h1>{item?.summary || item?.title || 'New chat'}</h1>
      {ticket && <small><Users/> Assigned team <strong>{item.owner}</strong></small>}
    </section>
    <div className="timeline" ref={scroll}>
      <h3>Conversation</h3>
      {ticket && <small className="event"><LockKeyhole/> Private conversation with IT Support</small>}
      {history && (history==='loading' ? <p>Loading conversation…</p> :
        <p role="alert">{history}<button onClick={()=>setHistory('loading')}>Retry</button></p>)}
      {!history && !messages.length && !busy && <article>
        <i><Sparkles/></i><div><strong>IT Support{guideTest && ' (guide test)'}</strong>
        <p>{ticket?'What would you like to know about this ticket?':'How can I help with your IT issue?'}</p>
        {ticket && <div className="prompts">{['Summarize this ticket','Who is handling this?'].map(q=>
          <button key={q} onClick={()=>{edit(q);input.current.focus()}}>{q}</button>)}</div>}</div>
      </article>}
      <div role="log">{[...messages,...(busy && !approval ? [{role:'user',content:draft},{role:'assistant',content:'Thinking…'}] : [])].map((m,index)=>{
        const user = m.role==='user'
        return <article key={index}><i className={user?'user':''}>{user?<UserRound/>:<Sparkles/>}</i>
          <div><strong>{user?'You':'IT Support'}</strong><p>{m.content}</p>
          {!!m.sources?.length && <small>Sources · {m.sources.join(', ')}</small>}
          {m.trace_id && <div className="prompts">{ratings[m.trace_id]? <small>Feedback saved</small> :
            <><button onClick={()=>rate(m.trace_id,'up')}>Helpful</button>
            <button onClick={()=>rate(m.trace_id,'down')}>Not helpful</button></>}</div>}</div></article>
      })}</div>
    </div>
    {approval ? <div className="composer">
      <strong>Administrator approval required · Simulation</strong>
      <p>{approval.action} · {approval.request}</p>
      {error && <p role="alert">{error}</p>}
      {approval.independent ?
        <button disabled={busy} onClick={()=>setHistory('loading')}>Waiting for reviewer · Check decision</button> :
        <div className="row"><button disabled={busy} onClick={()=>decide(false)}>Decline</button>
        <button disabled={busy} className="primary" onClick={()=>decide(true)}>Approve simulation</button></div>}
    </div> : <form className="composer" onSubmit={send}>
      {error && <p role="alert">{error}</p>}
      <textarea ref={input} aria-label="Message IT Support" placeholder="Message IT Support…" maxLength={2000}
        value={draft} disabled={busy || !!history} onChange={e=>edit(e.target.value)}
        onKeyDown={e=>{if(e.key==='Enter' && !e.shiftKey && !e.nativeEvent.isComposing){e.preventDefault();e.currentTarget.form.requestSubmit()}}}/>
      <div className="row"><small>{draft.length>1800 ? draft.length+'/2000' : 'Shift + Enter for a new line'}</small>
        <button className="primary" disabled={!draft.trim() || busy || !!history}>{busy?'Sending…':'Send'}<Send/></button></div>
    </form>}
  </>
}

createRoot(document.getElementById('root')).render(<App/>)
