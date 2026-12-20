import { FormEvent, useEffect, useRef, useState } from 'react';
import { Session } from './api';
import { OwnerApprovals } from './OwnerApprovals';
import type { ApprovalSelection, SourceBinding } from './escalation-api';
import { EscalationBody, EscalationContext, EscalationError, EscalationOperation, EscalationPage, EscalationView, StatusFilter, escalationApi, exactAnswer } from './escalation-api';
import { type Message, MessagingError, messagingApi } from './messaging-api';
import { clientLabel } from './owner-calendar-api';

type Intent = {
  readonly actor: string; readonly business?: string; readonly context: EscalationContext; readonly operation: EscalationOperation; readonly body: EscalationBody; readonly key: string;
  phase: 'sending' | 'uncertain' | 'confirmed' | 'blocked'; ambiguous: boolean; failedSession: Session;
};
export type EscalationSource = {
  context: EscalationContext;
  actor: string;
  business: string;
  messageId: string;
  signal: AbortSignal;
  verify: (message: Message | undefined, signal: AbortSignal) => Promise<boolean>;
  finish: (error?: string) => void;
  close: (focusCard?: boolean) => void;
};
type View = { generation: number; filter: StatusFilter; pages: EscalationPage[]; listed: boolean; listBusy: boolean; listError: string; selected: EscalationContext|null; detail: EscalationView|null; detailBusy: boolean; detailError: string; sourceBusy: boolean; sourceError: string; answer: string; notice: string; denied: boolean };
const blank = (generation: number): View => ({generation,filter:'PENDING',pages:[],listed:false,listBusy:false,listError:'',selected:null,detail:null,detailBusy:false,detailError:'',sourceBusy:false,sourceError:'',answer:'',notice:'',denied:false});
const statusLabel: Record<StatusFilter,string> = {PENDING:'Открытые',RESOLVED:'С ответом',CANCELLED:'Отменённые',EXPIRED:'Истёкшие',ALL:'Все'};
const validityLabel: Record<EscalationView['validity'],string> = {APPROVAL_LINKED:'Решение по заявке',SOURCE_CHANGED:'Источники изменились',CURRENT:'Запрос актуален',CONTROL_CHANGED:'Управление изменилось',CONTEXT_CHANGED:'Контекст диалога изменился',ASSIGNEE_REVOKED:'Ответственный потерял доступ владельца',EXPIRED:'Срок истёк',TERMINAL:'Запрос завершён'};
const closureLabel: Record<NonNullable<EscalationView['closure']>['reason'],string> = {OWNER_CANCELLED:'Отменён владельцем',CONTROL_CHANGED:'Изменилось управление',CONTEXT_CHANGED:'Изменился контекст',ASSIGNEE_REVOKED:'Ответственный потерял доступ',DEADLINE_ELAPSED:'Истёк срок'};
const contextOf = (v: EscalationView): EscalationContext => ({workspace:v.workspace_id,escalation:v.escalation_id,conversation:v.conversation_id,client:v.client_id});
const failure = (e: unknown) => e instanceof EscalationError&&e.code==='RATE_LIMITED'?'Слишком много запросов. Повторите позже.':e instanceof EscalationError&&e.code==='NOT_FOUND'?'Запрос не найден или недоступен.':e instanceof EscalationError&&e.code==='INVALID_REQUEST'?'Страница недоступна. Обновите очередь с начала.':'Не удалось прочитать запросы. Повторите чтение.';

function coverUpSummary(detail: EscalationView | null, business: string | undefined) {
  if (detail?.policy !== 'PRELIMINARY_INTAKE_OWNER_V1' || !detail.summary_current
    || detail.status !== 'PENDING' || detail.validity !== 'CURRENT') return null;
  const summary = detail.summary;
  return summary?.category === 'COVER_UP' && (!business || summary.business_id === business)
    && summary.status === 'OWNER_HANDOFF' ? summary : null;
}

async function businessQuestions(workspace: string, business: string, page: EscalationPage, signal: AbortSignal) {
  // The escalation page is scoped by Workspace. Verify its conversation and
  // client pair against the existing OWNER conversation projection.
  const key = (conversation: string, client: string) => `${conversation}/${client}`;
  const remaining = new Set(page.items.map(row => key(row.conversation_id, row.client_id)));
  const matches = new Set<string>();
  const visited = new Set<string>();
  let cursor: string | null = null;
  while (remaining.size && !signal.aborted) {
    const conversations = await messagingApi.conversations(workspace, cursor, signal);
    for (const row of conversations.items) {
      const identity = key(row.conversation_id, row.client_id);
      if (remaining.delete(identity) && row.business_id === business) matches.add(identity);
    }
    cursor = conversations.next_cursor;
    if (cursor === null) break;
    if (visited.has(cursor)) throw new EscalationError(502, 'INVALID_RESPONSE');
    visited.add(cursor);
  }
  return {...page, items: page.items.filter(row => matches.has(key(row.conversation_id, row.client_id)))};
}

// Mounted for the page lifetime, including auth recovery. No storage or effects
// that POST. The ref synchronously freezes one intention before double submit.
export function EscalationsPanel({session,workspace,business,recover,expired,accessDenied,accepted,approval,approvalChanged,openSource}: {
  session: Session|null; workspace: string; business?: string; recover: ()=>void; expired: ()=>void; accessDenied: ()=>void; accepted?: (context: EscalationContext)=>void; approval?:ApprovalSelection|null;
  approvalChanged?:(selection:ApprovalSelection)=>void;
  openSource?: (source: EscalationSource) => void;
}) {
  const owner=!!session&&session.memberships.some(m=>m.workspace_id===workspace&&m.role==='OWNER');
  const scope=useRef({session,workspace,business,owner,generation:0});
  const selection=useRef<{context: EscalationContext|null; epoch: number}>({context:null,epoch:0});
  if(scope.current.session!==session||scope.current.workspace!==workspace||scope.current.business!==business||scope.current.owner!==owner){
    scope.current={session,workspace,business,owner,generation:scope.current.generation+1};
    selection.current={context:null,epoch:selection.current.epoch+1};
  }
  const generation=scope.current.generation;
  const [related,setRelated]=useState<readonly string[]>([]);
  const [stored,setView]=useState<View>(()=>blank(generation));
  const view=stored.generation===generation?stored:blank(generation);
  const intent=useRef<Intent|null>(null), alive=useRef(true), denied=useRef(-1);
  const filter=useRef<StatusFilter>('PENDING'), sequence=useRef({list:0,detail:0}), reading=useRef({list:false,detail:false});
  const controllers=useRef(new Set<AbortController>());
  const detailRegion=useRef<HTMLElement|null>(null);
  const detailOpener=useRef<HTMLButtonElement|null>(null);
  const sourceRequest=useRef<AbortController|null>(null);
  const [,redraw]=useState(0);
  const current=()=>alive.current&&scope.current.generation===generation&&scope.current.owner&&denied.current!==generation;
  const sameActor=(p:Intent)=>p.actor===session?.user_account_id&&p.context.workspace===workspace&&p.business===business;
  const inDetail=(context:EscalationContext,epoch:number)=>current()&&selection.current.epoch===epoch&&selection.current.context?.escalation===context.escalation;
  const matching=(p:Intent)=>sameActor(p)&&selection.current.context?.escalation===p.context.escalation;
  const changed=()=>redraw(n=>n+1);
  const update=(patch:Partial<View>)=>{if(current())setView(v=>({...v,...patch}));};
  const controller=()=>{const c=new AbortController();controllers.current.add(c);return c;};
  function interrupt(){if(intent.current?.phase==='sending'){intent.current.phase='uncertain';intent.current.ambiguous=true;}}
  function authorization(e:unknown){
    if(!(e instanceof EscalationError||e instanceof MessagingError))return false;
    if(e.status===401&&e.code==='SESSION_REQUIRED'){interrupt();expired();return true;}
    if(e.status===403&&e.code==='CSRF_REJECTED'){interrupt();recover();return true;}
    if(e.status===403){interrupt();sourceRequest.current?.abort();denied.current=generation;controllers.current.forEach(c=>c.abort());setView({...blank(generation),denied:true});accessDenied();return true;}
    return false;
  }
  async function list(cursor:string|null=null, supersede=false){
    if(!current()||(reading.current.list&&!supersede))return;
    const seq=++sequence.current.list,c=controller(),status=filter.current;
    reading.current.list=true;
    update({...(cursor===null?{pages:[],listed:false}:{}),listBusy:true,listError:''});
    try {
      const page=await escalationApi.list(workspace,status,cursor,c.signal);
      if(!current()||seq!==sequence.current.list)return;
      const scoped=business?await businessQuestions(workspace,business,page,c.signal):page;
      if(!current()||c.signal.aborted||seq!==sequence.current.list)return;
      setView(v=>({...v,pages:cursor===null?[scoped]:[...v.pages,scoped],listed:true,listBusy:false}));
    } catch(e){if(!current()||seq!==sequence.current.list)return;if(!authorization(e))update({listBusy:false,listError:failure(e)});}
    finally {controllers.current.delete(c);if(current()&&seq===sequence.current.list)reading.current.list=false;}
  }
  async function read(context=selection.current.context){
    if(!context||!current()||reading.current.detail||intent.current?.phase==='sending')return;
    sourceRequest.current?.abort();
    const epoch=selection.current.epoch,seq=++sequence.current.detail,c=controller();
    const confirmed=intent.current?.phase==='confirmed'&&matching(intent.current)?intent.current:null;
    reading.current.detail=true;update({detail:null,detailBusy:true,detailError:'',sourceBusy:false,sourceError:''});
    try {
      const detail=await escalationApi.read(context,c.signal);
      if(!inDetail(context,epoch)||seq!==sequence.current.detail)return;
      update({detail,detailBusy:false});
      if(confirmed&&intent.current===confirmed){intent.current=null;changed();update({notice:'Решение сохранено. Актуальная карточка получена.'});}
    } catch(e){if(!inDetail(context,epoch)||seq!==sequence.current.detail)return;if(!authorization(e))update({detail:null,detailBusy:false,detailError:failure(e)});}
    finally {controllers.current.delete(c);if(inDetail(context,epoch)&&seq===sequence.current.detail)reading.current.detail=false;}
  }
  function choose(context:EscalationContext|null){
    if(!current())return;
    sourceRequest.current?.abort();
    interrupt();selection.current={context,epoch:selection.current.epoch+1};sequence.current.detail++;reading.current.detail=false;
    update({selected:context,detail:null,detailBusy:false,detailError:'',sourceBusy:false,sourceError:'',answer:'',notice:''});
    if(context)void read(context);
  }
  useEffect(()=>{
    alive.current=true;interrupt();filter.current='PENDING';reading.current={list:false,detail:false};sequence.current.list++;sequence.current.detail++;setView(blank(generation));
    if(owner){void list();const p=intent.current;if(p&&sameActor(p))choose(p.context);}
    return ()=>{alive.current=false;interrupt();sourceRequest.current?.abort();controllers.current.forEach(c=>c.abort());controllers.current.clear();};
  },[generation]);
  function selectFilter(value:StatusFilter){filter.current=value;choose(null);update({filter:value});void list(null,true);}
  async function send(p:Intent){
    if(!session||!current()||intent.current!==p||!matching(p)||reading.current.detail||p.phase!=='uncertain')return;
    sourceRequest.current?.abort();
    const epoch=selection.current.epoch,c=controller();p.phase='sending';p.failedSession=session;changed();update({detail:null,notice:'',detailError:'',sourceBusy:false,sourceError:'',answer:''});
    try {
      await escalationApi.command(p.context,p.operation,p.body,p.key,session.csrf_token,c.signal);
      if(!inDetail(p.context,epoch)||intent.current!==p)return;
      p.phase='confirmed';changed();update({notice:'Решение подтверждено сервером. Оно не отправлено клиенту.'});
      accepted?.(p.context);void list(null,true);void read();
    } catch(e){
      if(!inDetail(p.context,epoch)||intent.current!==p)return;
      p.phase='uncertain';changed();
      if(e instanceof EscalationError&&[401,403].includes(e.status)){p.ambiguous=true;if(authorization(e))return;}
      const definitive=e instanceof EscalationError&&[404,409,413,415,422,429].includes(e.status);
      if(definitive){
        p.phase='blocked';
        update({notice:p.ambiguous?'Повтор остановлен. Эта попытка отклонена; исходный результат всё ещё неизвестен.':'Решение отклонено: запрос изменился, завершён или недоступен. Прочитайте карточку и примите новое решение.'});
        void list(null,true);void read();
      } else {p.ambiguous=true;}
    } finally {controllers.current.delete(c);}
  }
  function start(operation:EscalationOperation,event?:FormEvent){
    event?.preventDefault();const d=view.detail;
    if(!session||!current()||!d||intent.current||reading.current.detail||!view.selected)return;
    if(operation==='RESOLVE'&&(!d.can_resolve||d.assignee_user_account_id!==session.user_account_id)||operation==='CANCEL'&&!d.can_cancel)return;
    if(operation==='RESOLVE'){try{exactAnswer(view.answer);}catch{update({notice:'Введите 1–512 символов Unicode, не только пробелы, без NUL и одиночных суррогатов (до 2048 байт UTF-8).'});return;}}
    const body:EscalationBody=Object.freeze({expected_conversation_id:d.conversation_id,expected_client_id:d.client_id,expected_escalation_version:d.version,expected_control_generation:d.current_context.control_generation,expected_context_version:d.current_context.context_version,...(operation==='RESOLVE'?{answer_text:view.answer}:{})});
    const p:Intent={actor:session.user_account_id,business,context:Object.freeze(contextOf(d)),operation,body,key:crypto.randomUUID(),phase:'uncertain',ambiguous:false,failedSession:session};
    intent.current=p;void send(p);
  }
  function showSource(binding: SourceBinding) {
    const detail = view.detail, context = selection.current.context;
    const summary = coverUpSummary(detail, business);
    if (!current() || !session || !context || !summary || !openSource || intent.current) return;
    const { message_id: messageId, source_version: version } = binding;
    const sameSource = (source: SourceBinding) => source.message_id === messageId && source.source_version === version;
    if (!summary.facts.some(fact => sameSource(fact.source))) return;

    sourceRequest.current?.abort();
    const c = new AbortController(), epoch = selection.current.epoch;
    sourceRequest.current = c;
    const active = () => inDetail(context, epoch) && !c.signal.aborted;
    update({sourceBusy:true,sourceError:''});
    openSource({
      context, actor:session.user_account_id, business:summary.business_id, messageId, signal:c.signal,
      async verify(message, signal) {
        if (!active() || signal.aborted) return false;
        try {
          // Recheck the server's source binding after reading history.
          const latest = await escalationApi.read(context, signal);
          if (!active() || signal.aborted) return false;
          const fact = coverUpSummary(latest, summary.business_id)?.facts.find(item => sameSource(item.source));
          if (!fact) {
            update({detail:latest});
            return false;
          }
          return !!message && message.conversation_id === context.conversation && message.message_id === messageId
            && message.direction === 'INBOUND' && message.current.state === 'VISIBLE'
            && (message.current.text ?? '').includes(fact.source.quote);
        } catch (e) {
          if (active() && !signal.aborted && !authorization(e)) {
            // A missing card cannot continue to vouch for a source.
            if (e instanceof EscalationError && e.status === 404) update({detail:null,detailError:failure(e)});
            throw e;
          }
          return false;
        }
      },
      finish(error = '') {
        if (active()) update({sourceBusy:false,sourceError:error});
      },
      close(focusCard = false) {
        if (active()) {
          update({sourceBusy:false});
          if (focusCard) detailRegion.current?.focus();
        }
        c.abort();
      },
    });
  }
  function discard(){
    if(intent.current?.phase==='sending'&&matching(intent.current))return;
    intent.current=null;changed();update({answer:'',notice:'Локальное ожидание завершено. Возможная серверная операция не отменена.'});void read();void list(null,true);
  }
  const p=intent.current,attached=!!p&&owner&&!view.denied&&matching(p);
  const last=view.pages.at(-1),d=view.detail;
  const coverUp = coverUpSummary(d, business);
  const Heading=business?'h3':'h2';
  useEffect(()=>{if(business&&d)detailRegion.current?.focus();},[business,d?.escalation_id]);
  function refreshAfterApproval(changed: ApprovalSelection) {
    void list(null,true);
    const active=selection.current.context;
    if(active&&related.includes(active.escalation))choose(active);
    approvalChanged?.(changed);
  }
  // Each item retains its own page clock; pages do not form a frozen snapshot.
  const seen=new Set<string>();
  return <>
    {p&&!attached&&<section className="panel alert" aria-label="Незавершённое решение"><p>В прежнем контексте осталось намерение решения. Здесь оно не показывается и не отправляется.</p><p>Завершение ожидания не отменяет возможную серверную операцию.</p><button onClick={discard}>Завершить ожидание решения</button></section>}
    {owner&&(view.denied?<section className="panel alert" role="alert"><p>Нет доступа к запросам владельца.</p><button onClick={recover}>Проверить доступ к запросам</button></section>:<section className={business?'escalations owner-decision-tasks':'panel escalations'} aria-label="Запросы владельцу">
      <div className="billing-heading"><Heading>Запросы владельцу</Heading><button className="secondary" disabled={view.listBusy} onClick={()=>void list()}>Обновить очередь</button></div>
      {session&&<OwnerApprovals key={generation} session={session} workspace={workspace} business={business} selected={approval??null}
        related={setRelated} recover={recover} expired={expired} denied={accessDenied} changed={refreshAfterApproval}/>}
      <p className="muted">Ответ на обращение из этой очереди сохраняется для мастера.</p>
      <label htmlFor="escalation-filter">Сохранённый статус</label><select id="escalation-filter" value={view.filter} onChange={e=>selectFilter(e.target.value as StatusFilter)}>{Object.entries(statusLabel).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select>
      {view.listBusy&&<p role="status">Загружаем очередь…</p>}{view.listError&&<p role="alert">{view.listError}</p>}
      {view.listed&&!view.pages.some(page=>page.items.length)&&<p>{business&&last?.next_cursor?'На загруженных страницах нет запросов выбранного бизнеса.':'Запросов с этим статусом нет.'}</p>}
      <ul className="escalation-list">{view.pages.flatMap(page=>page.items.map(item=>{
        if(seen.has(item.escalation_id)||item.status==='PENDING'&&item.validity!=='APPROVAL_LINKED'&&related.includes(item.escalation_id))return null;seen.add(item.escalation_id);
        return <li key={item.escalation_id}><button className="secondary" data-testid={`escalation-${item.escalation_id}`} aria-pressed={view.selected?.escalation===item.escalation_id} onClick={event=>{detailOpener.current=event.currentTarget;choose(contextOf(item));}}><strong>{item.validity==='APPROVAL_LINKED'?'Решение по заявке':'Требуется решение владельца'}</strong>{business&&<span>{clientLabel(item.client_id)}</span>}<span>{statusLabel[item.status]} · {validityLabel[item.validity]}</span><span>Ответственный: {item.assignee_user_account_id===session?.user_account_id?'вы':item.assignee_user_account_id}</span><small>Создан: {item.created_at} · Срок: {item.expires_at}</small><small>Наблюдение страницы: {page.observed_at}</small></button></li>;
      }))}</ul>
      {last?.next_cursor&&<button disabled={view.listBusy} onClick={()=>void list(last.next_cursor)}>Ещё запросы</button>}
      {view.listed&&last?.next_cursor===null&&view.pages.some(page=>page.items.length>0)&&<p>Конец очереди на момент чтения. Новые запросы появятся после обновления.</p>}
      {view.selected&&(d?.validity==='APPROVAL_LINKED'||!related.includes(view.selected.escalation))&&<section className="escalation-detail" aria-label="Карточка запроса" tabIndex={-1} ref={detailRegion}>
        {business&&<button type="button" className="secondary" disabled={p?.phase==='sending'} onClick={()=>{choose(null);detailOpener.current?.focus();}}>К списку запросов</button>}
        <div className="billing-heading"><h3>Решение владельца</h3><button className="secondary" disabled={view.detailBusy||p?.phase==='sending'} onClick={()=>void read()}>Обновить запрос</button></div>
        {view.detailBusy&&<p role="status">Читаем актуальный запрос…</p>}{view.detailError&&<p role="alert">{view.detailError}</p>}
        {d&&<><p>{d.question}</p>
          {d.policy==='PRELIMINARY_INTAKE_OWNER_V1'&&<div aria-label="Сводка запроса для решения">
            <h4>Предварительные сведения</h4>
            {coverUp && <p>Перекрытие старой татуировки</p>}
            {d.summary_current && d.summary && (!business || d.summary.business_id === business)
              ? <ul>{d.summary.facts.map((fact, index, facts) => {
                const { source } = fact;
                const first = facts.findIndex(item => item.source.message_id === source.message_id
                  && item.source.source_version === source.source_version) === index;
                return <li key={fact.field}>
                  <span>{fact.field}: {fact.value} · {fact.status} · источник {source.message_id}</span>
                  {coverUp && openSource && first && <button type="button" className="secondary"
                    disabled={view.sourceBusy || !!p} onClick={() => showSource(source)}>Открыть исходное сообщение</button>}
                </li>;
              })}</ul>
              : <p>Источники изменились. Прежняя сводка скрыта; требуется актуальный вопрос.</p>}
            {view.sourceBusy && <p role="status">Проверяем исходное сообщение…</p>}
            {d.validity!=='APPROVAL_LINKED'&&<p>Ответ на вопрос сохраняет решение. Подтверждение отдельных полей выполняется в Inbox.</p>}
          </div>}
          {d.context_hold&&<p role="status">{d.context_hold.reason==='CONTEXT_POLICY_PAUSED'?'Сверка приостановлена оператором.':d.context_hold.reason==='CONTEXT_INPUT_PENDING'?'Входящий контекст ещё обрабатывается.':d.context_hold.reason==='CONTEXT_UNRESOLVED'?'Контекст оставлен неразрешённым.':d.context_hold.reason==='CONTEXT_COVERAGE_REQUIRED'?'Доступной истории недостаточно.':d.context_hold.reason==='NEW_OBSERVATION'?'Есть новые наблюдения канала.':'Контекст требует сверки владельцем.'} Сохранение ответа сейчас недоступно. Отмена определяется текущими правами сервера.</p>}<dl><dt>Сохранённый статус</dt><dd>{statusLabel[d.status]}</dd><dt>Текущая применимость</dt><dd>{validityLabel[d.validity]}</dd><dt>Ожидание</dt><dd>{d.waiting==='WAITING_FOR_HUMAN'?'Ожидается решение владельца':'Актуального ожидания нет'}</dd><dt>Ответственный</dt><dd>{d.assignee_user_account_id===session?.user_account_id?'Вы':d.assignee_user_account_id}</dd><dt>Создан</dt><dd>{d.created_at}</dd><dt>Срок запроса</dt><dd>{d.expires_at}</dd><dt>Состояние прочитано</dt><dd>{d.observed_at}</dd><dt>Режим при чтении</dt><dd>{d.current_context.control_mode==='HUMAN'?'Управление у мастера':'Сохранён режим AI'}</dd></dl>
          <p className="muted">Срок определяет сервер; это не обещание времени ответа клиенту.</p>
          <details><summary>Связанный диалог и клиент</summary><dl><dt>Запрос</dt><dd>{d.escalation_id}</dd><dt>Диалог</dt><dd>{d.conversation_id}</dd><dt>Клиент</dt><dd>{d.client_id}</dd></dl></details>
          <h4>Внутренние напоминания</h4><ul>{d.reminders.map(r=><li key={r.ordinal}>Напоминание {r.ordinal}: срок {r.due_at}; {r.recorded_at?`записано ${r.recorded_at}`:'запись отсутствует'}</li>)}</ul>
          <p className="muted">Запись напоминания не означает отправку уведомления или прочтение владельцем.</p>
          <p role={d.maintenance==='FAILED'?'alert':'status'}>{d.maintenance==='FAILED'?'Ошибка обслуживания напоминаний. Это не завершает запрос.':d.maintenance==='COMPLETE'?'Обслуживание напоминаний завершено.':'Обслуживание напоминаний запланировано.'}</p>
          {d.resolution&&<div><h4>Сохранённый внутренний ответ</h4><p className="exact-answer">{d.resolution.answer_text}</p><p>Сохранил: {d.resolution.actor_user_account_id} · {d.resolution.completed_at}</p></div>}
          {d.closure&&<p>{closureLabel[d.closure.reason]} · {d.closure.completed_at}{d.closure.actor_user_account_id?` · Владелец: ${d.closure.actor_user_account_id}`:''}</p>}
          {d.validity!=='APPROVAL_LINKED'&&<form onSubmit={e=>start('RESOLVE',e)}><label htmlFor="escalation-answer">Внутренний ответ владельца</label><textarea id="escalation-answer" value={view.answer} disabled={!!p||!d.can_resolve||d.assignee_user_account_id!==session?.user_account_id} onChange={e=>update({answer:e.target.value})} rows={3}/><div className="control-actions"><button type="submit" disabled={!!p||!d.can_resolve||d.assignee_user_account_id!==session?.user_account_id}>Сохранить внутренний ответ</button><button type="button" className="secondary" disabled={!!p||!d.can_cancel} onClick={()=>start('CANCEL')}>Отменить запрос</button></div></form>}
        </>}
        {view.sourceError&&<p role="alert">{view.sourceError}</p>}
        {view.notice&&<p role="status">{view.notice}</p>}
        {attached&&p&&<div className="notice" aria-live="polite">
          {p.phase==='sending'&&<p>Сохраняем решение… Повторный submit заблокирован.</p>}
          {p.phase==='confirmed'&&<><p>Решение подтверждено. Повторяется только чтение.</p><button disabled={view.detailBusy} onClick={()=>{void read();void list(null,true);}}>Повторить чтение запроса</button></>}
          {p.phase==='uncertain'&&<><p>Результат решения неизвестен. Исходное намерение сохранено в памяти страницы.</p>{session===p.failedSession?<button onClick={recover}>Проверить сессию для решения</button>:<button disabled={view.detailBusy} onClick={()=>void send(p)}>Повторить исходное решение</button>}</>}
          {p.phase==='blocked'&&<p>Повтор решения остановлен. Для нового намерения завершите ожидание и проверьте свежую карточку.</p>}
          {p.phase!=='sending'&&p.phase!=='confirmed'&&<><p>Завершение ожидания не отменяет возможную серверную операцию.</p><button className="secondary" onClick={discard}>Завершить ожидание решения</button></>}
        </div>}
      </section>}
    </section>)}
  </>;
}
